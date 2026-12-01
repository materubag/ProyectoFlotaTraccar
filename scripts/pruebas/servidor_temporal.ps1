# Cierra los servidores temporales del puerto 8079 (el contenedor no tiene ps ni pkill).
function Stop-ServidorTemporal {
    docker exec flota-odoo sh -c 'for p in /proc/[0-9]*; do grep -qa "http-port=807[9]" $p/cmdline 2>/dev/null && kill ${p#/proc/}; done; true'
}
