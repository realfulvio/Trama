"""Use the worksheet formula engine with the local variables of an XY transform."""
import ast
from dataclasses import dataclass
from functools import lru_cache

import pandas as pd

from .data import ELEMENTWISE_FORMULA_FUNCTIONS, FUNCTIONS, _formula_tree, formula
from .field_error import FieldError

VARIABLES = {"X", "Y", "K"}
ROW_FUNCTIONS = ELEMENTWISE_FORMULA_FUNCTIONS.keys() | {"IF", "AND", "OR", "NOT"}


@dataclass(frozen=True)
class XYFormula:
    expression: str
    references: frozenset
    rowwise: bool
    slope: str | None

    def evaluate(self, x, y, coefficient):
        variables = pd.DataFrame({"X": x, "Y": y, "K": coefficient}, index=x.index)
        return formula(variables, self.expression)

    def scales(self, x, y, coefficient):
        if self.slope is None:
            return None
        variables = pd.DataFrame({"X": x, "Y": y, "K": coefficient}, index=x.index)
        return formula(variables, self.slope)


def _mentions(node, variable):
    return any(isinstance(item, ast.Name) and item.id == variable for item in ast.walk(node))


def _affine_slope(node, variable):
    """Derive a slope only for an expression structurally affine in this variable."""
    if not _mentions(node, variable):
        return ast.Constant(0)
    if isinstance(node, ast.Name):
        return ast.Constant(1)
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
        return ast.UnaryOp(op=node.op, operand=_affine_slope(node.operand, variable))
    if isinstance(node, ast.BinOp):
        if isinstance(node.op, (ast.Add, ast.Sub)):
            return ast.BinOp(left=_affine_slope(node.left, variable), op=node.op,
                             right=_affine_slope(node.right, variable))
        if isinstance(node.op, (ast.Mult, ast.Div)) and not _mentions(node.right, variable):
            return ast.BinOp(left=_affine_slope(node.left, variable), op=node.op, right=node.right)
        if isinstance(node.op, ast.Mult) and not _mentions(node.left, variable):
            return ast.BinOp(left=node.left, op=node.op, right=_affine_slope(node.right, variable))
        if isinstance(node.op, ast.Pow) and isinstance(node.right, ast.Constant):
            if node.right.value == 1:
                return _affine_slope(node.left, variable)
            if node.right.value == 0:
                return ast.Constant(0)
    raise ValueError("Non-affine expression")


@lru_cache(maxsize=128)
def _parse(expression, axis):
    expression = expression.strip()
    # Accept both the right-hand side and an explicit X= or Y= assignment.
    prefix, equals, right = expression.partition("=")
    if equals and prefix.strip() == axis and not right.startswith("="):
        expression = right.strip()
    tree, seed = _formula_tree(expression)
    calls = [node for node in ast.walk(tree) if isinstance(node, ast.Call)]
    if seed is not None or any(not isinstance(node.func, ast.Name) or node.func.id.upper() not in FUNCTIONS
                               for node in calls):
        raise ValueError("Use supported worksheet functions in XY formulas.")
    call_names = {node.func for node in calls}
    references = frozenset(node.id for node in ast.walk(tree) if isinstance(node, ast.Name) and node not in call_names)
    if not references <= VARIABLES:
        raise ValueError("Use only X, Y and K as variables in XY formulas.")
    rowwise = all(node.func.id.upper() in ROW_FUNCTIONS
                  or (node.func.id.upper() in {"SUM", "MIN", "MAX"} and len(node.args) > 1)
                  for node in calls)
    slope = None
    if rowwise:
        try:
            slope = ast.unparse(_affine_slope(tree.body, axis))
        except ValueError:
            pass
    specification = XYFormula(expression, references, rowwise, slope)
    sample = pd.Series([1., 2.])
    tested = specification.evaluate(sample, sample, 1.)
    if not pd.api.types.is_numeric_dtype(tested) or pd.api.types.is_bool_dtype(tested):
        raise ValueError("An XY formula must return numbers.")
    if slope is not None:
        try:
            specification.scales(sample, sample, 1.)
        except ValueError:
            specification = XYFormula(expression, references, rowwise, None)
    return specification


def parse(expression, axis, field):
    if not isinstance(expression, str) or len(expression) > 2048:
        raise FieldError(field, "Enter a formula of up to 2048 characters.")
    try:
        return _parse(expression, axis)
    except ValueError as error:
        raise FieldError(field, str(error)) from error
