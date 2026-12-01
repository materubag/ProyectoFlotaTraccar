# -*- coding: utf-8 -*-
{
    'name': 'Fleet Rutas — Sistema de Monitoreo de Rutas Universitarias',
    'version': '16.0.2.6.9',
    'category': 'Fleet',
    'summary': 'Monitoreo y evaluación de rutas de transporte universitario con métricas ISO/IEC 25010',
    'description': """
Sistema de Monitoreo y Evaluación de Rutas de Transporte Universitario
======================================================================
Ecosistema que integra Odoo 16, Traccar Server y PostgreSQL para el control
y auditoría de flota vehicular universitaria bajo estándares de calidad ISO/IEC 25010.

Características implementadas:
------------------------------
* Arquitectura de Integración: API REST Traccar bidireccional, webhook en tiempo real y tolerancia a fallos.
* Modelado Relacional: Rutas, paradas/puntos de control geográficos, recorridos y telemetría GPS histórica.
* Motor de Detección: Haversine, cálculo de retrasos con ventana de tolerancia, validación de paradas y desvíos espaciales.
* Motor de Métricas Dinámicas: Indicadores de operación de transporte y métricas SQA (integridad, exactitud, tiempos).
* Dashboards y Analítica: Cuadro de mando OWL nativo en Odoo y vistas SQL materializadas para Power BI.
    """,
    'author': 'Proyecto Flota Traccar',
    'license': 'LGPL-3',
    'depends': [
        'base',
        'fleet',
        'fleet_traccar',
        'web',
        'mail',
        'portal',
        'auth_password_policy',
    ],
    'data': [
        'security/mobile_security.xml',
        'security/ir.model.access.csv',
        'data/scheduled_actions.xml',
        'data/seguridad.xml',
        'views/fleet_dashboard_views.xml',
        'views/fleet_metricas_views.xml',
        'views/fleet_recorrido_views.xml',
        'views/fleet_ruta_views.xml',
        'views/res_config_settings_views.xml',
        'views/fleet_vehicle_ui_views.xml',
        'views/menu_views.xml',
        'views/mobile_views.xml',
        'views/fleet_alta_views.xml',
        'views/login_views.xml',
        'data/idioma.xml',
    ],
    'demo': ['data/fleet_rutas_demo.xml'],
    'assets': {
        'web.assets_frontend': [
            'fleet_rutas/static/src/css/fleet_login.css',
        ],
        'web.assets_backend': [
            'fleet_rutas/static/src/css/fleet_dashboard.css',
            'fleet_rutas/static/src/css/fleet_sidebar.css',
            'fleet_rutas/static/src/css/fleet_analytics.css',
            'fleet_rutas/static/src/js/fleet_sidebar.js',
            'fleet_rutas/static/src/js/theme_service.js',
            'fleet_rutas/static/src/js/color_picker_field.js',
            'fleet_rutas/static/src/js/fleet_ui_fields.js',
            'fleet_rutas/static/src/js/plate_logic.js',
            'fleet_rutas/static/src/js/plate_field.js',
            'fleet_rutas/static/src/js/dashboard_metrics.js',
            'fleet_rutas/static/src/css/trip_history.css',
            'fleet_rutas/static/src/js/history_logic.js',
            'fleet_rutas/static/src/js/trip_history.js',
            'fleet_rutas/static/src/js/assignment_logic.js',
            'fleet_rutas/static/src/js/trip_timetable.js',
            'fleet_rutas/static/src/js/trip_assignments.js',
            'fleet_rutas/static/src/js/app_accounts.js',
            'fleet_rutas/static/src/js/quality_data.js',
            'fleet_rutas/static/src/js/transport_data.js',
            'fleet_rutas/static/src/js/analytics_data.js',
            'fleet_rutas/static/src/js/quality_charts.js',
            'fleet_rutas/static/src/js/fleet_analytics.js',
            'fleet_rutas/static/src/js/fleet_dashboard.js',
        ],
    },
    'installable': True,
    'application': False,
    'auto_install': False,
    'sequence': 10,
}
