// node scripts/generar_datos_dashboard.mjs --count=10000 --routes=20 --days=365 --seed=741 --output=tmp/dashboard-prueba.json
import {readFileSync,writeFileSync,mkdirSync} from 'node:fs';
import {dirname,resolve} from 'node:path';
const options=Object.fromEntries(process.argv.slice(2).map(a=>a.replace(/^--/,'').split('=')));
const source=readFileSync(new URL('../addons/fleet_rutas/static/src/js/analytics_demo.js',import.meta.url),'utf8');
const {generateAnalyticsData}=await import('data:text/javascript;base64,'+Buffer.from(source).toString('base64'));
const config=Object.fromEntries(['count','routes','days','seed','now'].filter(k=>k in options).map(k=>[k,Number(options[k])]));
const start=performance.now(),data=generateAnalyticsData(config),output=resolve(options.output||'tmp/dashboard-prueba.json');
mkdirSync(dirname(output),{recursive:true});writeFileSync(output,JSON.stringify(data));
console.log(JSON.stringify({archivo:output,recorridos:data.trips.length,rutas:data.routes.length,incidencias:data.incidents.length,evaluaciones:data.checks.length,milisegundos:Math.round(performance.now()-start),origen:'simulado; no se escribe en Odoo'},null,2));
