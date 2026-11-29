/** @odoo-module **/
/** Datos reproducibles en memoria. Nunca escribe registros de Odoo. */
export function generateAnalyticsData({count=5000, seed=741, routes=12, days=365, now=Date.now()}={}) {
    if (!Number.isInteger(count) || count<10 || count>20000 || !Number.isInteger(routes) || routes<1 || routes>40 || !Number.isInteger(days) || days<1 || days>1095) throw new Error('Use 10–20.000 recorridos, 1–40 rutas y 1–1095 días.');
    let state=seed>>>0;
    const random=()=>{state=(1664525*state+1013904223)>>>0;return state/4294967296;};
    const stamp=ms=>new Date(ms).toISOString().slice(0,19).replace('T',' ');
    const data={routes:[],vehicles:[],trips:[],metrics:[],incidents:[],checks:[],gpsGroups:[],originalGroups:[],syncs:[]};
    for(let r=1;r<=routes;r++) {
        data.routes.push({id:r,name:`Ruta prueba ${r}: Campus ${r}`,distancia_estimada_km:8+r,estado:'activa'});
        data.vehicles.push({id:r,license_plate:`DEMO-${String(r).padStart(3,'0')}`,display_name:`Bus de prueba ${r}`});
    }
    const types=['retraso','parada_omitida','desviacion','incompleto','senal_perdida'];
    for(let i=1;i<=count;i++) {
        const r=1+Math.floor(random()*routes), vehicle=1+Math.floor(random()*routes), day=Math.floor(random()*days);
        const start=now-(day+1)*86400000+Math.floor(random()*3600000), planned=25+r*2, delay=random()*8+(r%4===0?5:0);
        const duration=planned+(random()-.25)*15, punctuality=Math.max(35,100-delay*3);
        const pair=[i,`DEMO-${i}`], route=[r,data.routes[r-1].name];
        const trip={id:i,name:pair[1],ruta_id:route,vehicle_id:[vehicle,data.vehicles[vehicle-1].license_plate],simulado:true,estado:random()<.15?'con_incidencias':'completado',fecha_inicio:stamp(start),fecha_fin_estimada:stamp(start+planned*60000),fecha_inicio_real:stamp(start),fecha_fin_real:stamp(start+duration*60000)};
        data.trips.push(trip);
        const original=random()>.15, validated=random()>.25, gps=Math.floor(30+random()*200);
        data.metrics.push({id:i,recorrido_id:pair,ruta_id:route,fecha_recorrido:trip.fecha_inicio,pct_cumplimiento_ruta:85+random()*15,pct_puntualidad:punctuality,retraso_promedio_min:delay,pct_paradas_cumplidas:90+random()*10,pct_desviacion_ruta:random()*12,diferencia_distancia_km:random()*3,duracion_real_min:duration,distancia_real_km:8+r+random()*2,integridad_gps_pct:85+random()*15,exactitud_sincronizacion_pct:original?95+random()*5:0,tiempo_respuesta_ms:50+random()*600,tasa_verdaderos_positivos_pct:validated?80+random()*20:0,calidad_sync_disponible:original,deteccion_validada:validated});
        data.gpsGroups.push({recorrido_id:pair,__count:gps});
        if(original)data.originalGroups.push({recorrido_id:pair,__count:gps});
        for(let j=0;j<4;j++)data.checks.push({id:i*4+j,recorrido_id:pair,parada_id:[r*10+j,`Parada ${j+1} · Ruta ${r}`],cumplida:random()>.04,retraso_min:Math.max(0,delay+(random()-.5)*5)});
        if(random()<.45)data.incidents.push({id:i,recorrido_id:pair,tipo:types[Math.floor(random()*types.length)],severidad:['baja','media','alta','critica'][Math.floor(random()*4)],timestamp:stamp(start+600000),descripcion:'Evento sintético de prueba',resuelta:random()>.3,validacion:validated?(random()>.15?'verdadero':'falso'):'pendiente'});
    }
    for(let d=0;d<days;d++) {
        const start=now-(d+1)*86400000, error=random()<.07;
        data.syncs.push({id:d+1,fecha_inicio:stamp(start),fecha_fin:stamp(start+3000),estado:error?'error':'completado',duracion_segundos:1+random()*8,registros_nuevos:Math.floor(random()*900),registros_duplicados:Math.floor(random()*100),registros_error:error?Math.floor(random()*30)+1:0});
    }
    return data;
}
