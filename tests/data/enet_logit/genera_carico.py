"""Campione riproducibile, non sovrascrive i file."""
import csv,math,random,sys
if len(sys.argv)!=2:sys.exit('Uso: python genera_carico.py carico.csv')
rnd=random.Random(161)
with open(sys.argv[1],'x',encoding='utf-8',newline='') as stream:
    writer=csv.writer(stream,lineterminator='\n')
    writer.writerow(['ID', 'X1', 'X2', 'X3', 'X4', 'X5', 'X6', 'X7', 'X8', 'Y', 'Fold'])
    for i in range(1,50001):
        writer.writerow([i,(u:=rnd.gauss(0,1)),(v:=rnd.gauss(0,1)),u+.05*rnd.gauss(0,1),*[rnd.gauss(0,1) for _ in range(5)],int(rnd.random()<1/(1+math.exp(v-u))),1+i%5])
