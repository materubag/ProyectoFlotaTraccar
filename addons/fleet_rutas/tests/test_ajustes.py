"""Colores, idioma, cumplimiento de paradas y panel de Grafana."""
import importlib.util
from types import SimpleNamespace

import pytest

import odoo_doble as doble
from odoo_doble import Entorno, Filas, Parametros, Registro, Tabla, modelo


@pytest.fixture
def importar(monkeypatch):
    return doble.instalar(monkeypatch)


def test_paletas_de_colores(importar):
    m = importar('models.res_config_settings')
    parametros = Parametros()
    ajustes = modelo(m.ResConfigSettings, Entorno({'ir.config_parameter': parametros}))
    assert ajustes.get_theme_colors() == m.PALETA_TRAZABUS
    ajustes.set_theme_colors({'primary': '#111111', 'card': '', 'otro': 'x'})
    assert ajustes.get_theme_colors()['primary'] == '#111111'
    assert 'fleet_rutas.color_card' not in parametros.valores
    for tema, primario in (('odoo', '#714b67'), ('ibm', '#0f62fe'), ('transito', '#0e6027'),
                           ('marino', '#1d4ed8'), ('carbon', '#393939'), ('trazabus', '#0057ff')):
        assert getattr(ajustes, 'action_apply_theme_' + tema)()['tag'] == 'reload'
        assert ajustes.get_theme_colors()['primary'] == primario


@pytest.mark.parametrize('guardado,aplicado', [
    ('#123abc', '#123abc'), ('rojo;}</style>', '#0057ff'), (False, '#0057ff')])
def test_solo_se_inyectan_colores_validos(importar, monkeypatch, guardado, aplicado):
    tema = importar('controllers.tema')
    env = Entorno({'ir.config_parameter': Parametros(fleet_rutas__color_primary=guardado)})
    monkeypatch.setattr(tema, 'request', SimpleNamespace(env=env))
    assert tema.con_tema('a { color: #714b67 }') == 'a { color: %s }' % aplicado


def test_espanol_se_activa_una_sola_vez(importar):
    m = importar('models.fleet_idioma')
    parametros, hechos = Parametros(), []
    contactos = Registro(id=9)
    usuarios = Tabla([Registro(id=1, partner_id=contactos)])
    env = Entorno({
        'ir.config_parameter': parametros, 'res.users': usuarios,
        'ir.module.module': Tabla(search=lambda dominio: SimpleNamespace(
            _update_translations=lambda idiomas: hechos.append(idiomas))),
        'ir.default': Tabla(set=lambda *a: hechos.append(a))})
    idioma = modelo(m.FleetIdioma, env, _activate_lang=hechos.append)
    idioma._fleet_activar_espanol()
    assert contactos.lang == 'es_EC'
    assert len(hechos) == 3
    idioma._fleet_activar_espanol()
    assert len(hechos) == 3


@pytest.mark.parametrize('cumplida,retraso,estado', [
    (False, 0, 'omitida'), (True, 9, 'tardía'), (True, -9, 'adelantada'), (True, 2, 'puntual')])
def test_estado_de_cumplimiento(importar, cumplida, retraso, estado):
    m = importar('models.fleet_cumplimiento_parada')
    registro = Registro(id=1, cumplida=cumplida, retraso_min=retraso, ensure_one=lambda: None,
                        parada_id=Registro(id=1, name='Parque', tolerancia_min=5), recorrido_id=False)
    assert m.FleetCumplimientoParada.estado_cumplimiento(registro) == estado
    m.FleetCumplimientoParada._compute_display_name([registro])
    assert registro.display_name == 'Parque (?)'


def reportes(monkeypatch):
    """fleet_reports es otro addon: se carga su modelo con el mismo doble de Odoo."""
    ruta = doble.ADDON.parent / 'fleet_reports' / 'models' / 'fleet_reports_dashboard.py'
    spec = importlib.util.spec_from_file_location('reportes_doble', ruta)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_configuracion_de_grafana(importar, monkeypatch):
    m = reportes(monkeypatch)
    parametros = Parametros(fleet_reports__grafana_refresh_interval='1')
    panel = modelo(m.FleetReportsDashboard, Entorno({'ir.config_parameter': parametros}))
    monkeypatch.setattr(m, 'request', SimpleNamespace(
        httprequest=SimpleNamespace(host_url='http://10.0.0.5:8069/')))
    monkeypatch.delenv('GRAFANA_PORT', raising=False)
    config = panel.get_grafana_config()
    assert config['base_url'] == 'http://10.0.0.5:3000'
    assert config['refresh_interval'] == 5
    assert 'fleet-traccar-main' in config['embed_url']
    parametros.valores['fleet_reports.grafana_refresh_interval'] = 'x'
    assert panel.get_grafana_config()['refresh_interval'] == 30
    assert m.grafana_browser_url('https://paneles.ec/', 'http://a/') == 'https://paneles.ec'
    for configurada, navegador, puerto in (('ftp://x.ec', 'http://a/', 3000), ('', 'nada', 3000),
                                           ('', 'http://a/', 99999)):
        with pytest.raises(ValueError):
            m.grafana_browser_url(configurada, navegador, puerto)
