"""
Doble mínimo de Odoo para probar la lógica de los modelos sin servidor ni base de datos.

No sustituye a las pruebas de integración (que usan el ORM real): permite ejercitar las
reglas de cada método con registros en memoria.
"""
import importlib
import json
import operator
import sys
import types
from datetime import date, datetime
from pathlib import Path

ADDON = Path(__file__).resolve().parents[1]
PAQUETE = 'flota_doble'


# ── Módulos falsos de odoo ────────────────────────────────────────────────

class UserError(Exception):
    pass


class ValidationError(Exception):
    pass


class AccessError(Exception):
    pass


class AccessDenied(Exception):
    pass


class _Campo:
    def __init__(self, *args, **kwargs):
        self.args, self.kwargs = args, kwargs


class _Datetime(_Campo):
    fijo = datetime(2026, 11, 29, 15, 0, 0)

    @classmethod
    def now(cls):
        return cls.fijo

    @staticmethod
    def to_datetime(valor):
        if not valor:
            return None
        return valor if isinstance(valor, datetime) else datetime.fromisoformat(str(valor))

    @staticmethod
    def from_string(valor):
        return datetime.fromisoformat(valor) if valor else None

    @staticmethod
    def to_string(valor):
        return valor.strftime('%Y-%m-%d %H:%M:%S') if valor else False

    @staticmethod
    def context_timestamp(registro, valor):
        return valor


class _Date(_Campo):
    @staticmethod
    def to_date(valor):
        if not valor:
            return None
        return valor if isinstance(valor, date) else date.fromisoformat(str(valor)[:10])

    @staticmethod
    def to_string(valor):
        return valor.isoformat() if valor else False

    @staticmethod
    def today():
        return _Datetime.fijo.date()

    context_today = staticmethod(lambda registro: _Datetime.fijo.date())


def _identidad(funcion):
    return funcion


def _decorador(*args, **kwargs):
    return _identidad


class _Modelo:
    pass


class Respuesta:
    def __init__(self, body='', status=200, headers=None, **kwargs):
        self.data, self.status_code = body, status
        self.headers = dict(headers or [])


class _Peticion:
    """Sustituye a odoo.http.request; cada prueba asigna lo que necesite."""

    def __getattr__(self, nombre):
        raise AttributeError('La prueba no definió request.%s' % nombre)


def _modulo(nombre, **atributos):
    m = types.ModuleType(nombre)
    m.__dict__.update(atributos)
    return m


def _modulos():
    campos = _modulo('odoo.fields', Datetime=_Datetime, Date=_Date)
    for nombre in ('Char', 'Text', 'Integer', 'Float', 'Boolean', 'Selection', 'Many2one', 'One2many',
                   'Many2many', 'Binary', 'Html', 'Image', 'Json', 'Monetary', 'Reference'):
        setattr(campos, nombre, type(nombre, (_Campo,), {}))
    api = _modulo('odoo.api', model=_identidad, model_create_multi=_identidad, depends=_decorador,
                  constrains=_decorador, onchange=_decorador, depends_context=_decorador,
                  ondelete=_decorador, autovacuum=_identidad)
    modelos = _modulo('odoo.models', Model=_Modelo, AbstractModel=_Modelo, TransientModel=_Modelo)
    excepciones = _modulo('odoo.exceptions', UserError=UserError, ValidationError=ValidationError,
                          AccessError=AccessError, AccessDenied=AccessDenied)

    def route(*args, **kwargs):
        return _identidad

    http = _modulo('odoo.http', Controller=type('Controller', (), {}), route=route, request=_Peticion(),
                   Response=Respuesta, content_disposition=lambda n: 'attachment; filename="%s"' % n)
    herramientas = _modulo('odoo.tools', config={})
    inicio = _modulo('odoo.addons.web.controllers.home', Home=type('Home', (), {}))
    odoo = _modulo('odoo', fields=campos, api=api, models=modelos, exceptions=excepciones, http=http,
                   tools=herramientas, SUPERUSER_ID=1, _=lambda texto, *a: texto)
    return {'odoo': odoo, 'odoo.fields': campos, 'odoo.api': api, 'odoo.models': modelos,
            'odoo.exceptions': excepciones, 'odoo.http': http, 'odoo.tools': herramientas,
            'odoo.addons': _modulo('odoo.addons'), 'odoo.addons.web': _modulo('odoo.addons.web'),
            'odoo.addons.web.controllers': _modulo('odoo.addons.web.controllers'),
            'odoo.addons.web.controllers.home': inicio}


def instalar(monkeypatch):
    """Registra el doble mientras dura una prueba y devuelve un importador del módulo."""
    for nombre, modulo in _modulos().items():
        monkeypatch.setitem(sys.modules, nombre, modulo)
    for sufijo in ('', '.models', '.controllers', '.services'):
        carpeta = ADDON / sufijo.lstrip('.') if sufijo else ADDON
        paquete = _modulo(PAQUETE + sufijo)
        paquete.__path__ = [str(carpeta)]
        monkeypatch.setitem(sys.modules, PAQUETE + sufijo, paquete)
    for nombre in [n for n in sys.modules if n.startswith(PAQUETE + '.') and n.count('.') > 1]:
        monkeypatch.delitem(sys.modules, nombre)

    def importar(ruta):
        return importlib.import_module('%s.%s' % (PAQUETE, ruta))

    return importar


# ── Registros en memoria ──────────────────────────────────────────────────

def _valor(registro, campo):
    for parte in campo.split('.'):
        registro = getattr(registro, parte, False)
    if isinstance(registro, Filas):
        return registro.ids
    return getattr(registro, 'id', registro) if isinstance(registro, Registro) else registro


_OPERADORES = {
    '=': operator.eq, '!=': operator.ne, '<': operator.lt, '<=': operator.le, '>': operator.gt, '>=': operator.ge,
    'in': lambda a, b: bool(set(a) & set(b)) if isinstance(a, list) else a in b,
    'not in': lambda a, b: a not in b,
    '=like': lambda a, b: str(a).startswith(str(b).rstrip('%')),
    '=ilike': lambda a, b: str(a).lower() == str(b).replace('\\', '').lower(),
}


def cumple(registro, dominio):
    """Evalúa un dominio de Odoo (notación polaca con & implícito)."""
    pila = []
    for termino in reversed(list(dominio)):
        if termino == '|':
            a, b = pila.pop(), pila.pop()
            pila.append(a or b)
        elif termino == '&':
            a, b = pila.pop(), pila.pop()
            pila.append(a and b)
        else:
            campo, op, esperado = termino
            actual = _valor(registro, campo)
            if isinstance(actual, datetime) and isinstance(esperado, str):
                esperado = datetime.fromisoformat(esperado)
            if op in ('<', '<=', '>', '>=') and (actual is False or actual is None):
                pila.append(False)
            else:
                pila.append(_OPERADORES[op](actual, esperado))
    return all(pila)


class Registro:
    """Un registro: sus campos son atributos y se comporta como un conjunto de uno."""

    def __init__(self, **valores):
        self.__dict__.update(valores)
        self.__dict__.setdefault('id', 0)

    def __bool__(self):
        return bool(self.id)

    def __iter__(self):
        return iter([self] if self else [])

    def __len__(self):
        return 1 if self else 0

    def __getitem__(self, clave):
        return getattr(self, clave) if isinstance(clave, str) else Filas([self] if self else [])[clave]

    @property
    def ids(self):
        return [self.id] if self else []

    def ensure_one(self):
        assert self

    def exists(self):
        return self

    def write(self, valores):
        self.__dict__.update(valores)
        return True

    def sudo(self):
        return self

    def mapped(self, campo):
        return Filas(self).mapped(campo)

    def filtered(self, criterio):
        return Filas(self).filtered(criterio)

    def sorted(self, key=None, reverse=False):
        return Filas(self).sorted(key, reverse)


class Vacio(Registro):
    """Conjunto vacío: como en Odoo, cualquier campo vale False."""

    def __init__(self):
        super().__init__(id=0)

    def __getattr__(self, nombre):
        if nombre.startswith('__'):
            raise AttributeError(nombre)
        return False


class Filas(list):
    """Conjunto de registros. Con un único elemento deja leer sus campos directamente."""

    def __getattr__(self, nombre):
        if nombre.startswith('__'):
            raise AttributeError(nombre)
        if not self:
            return False
        assert len(self) == 1, 'Se esperaba un solo registro para %s' % nombre
        return getattr(self[0], nombre)

    def __setattr__(self, nombre, valor):
        for registro in self:
            setattr(registro, nombre, valor)

    def __getitem__(self, clave):
        if isinstance(clave, slice):
            return Filas(super().__getitem__(clave))
        if isinstance(clave, str):
            return getattr(self, clave)
        return super().__getitem__(clave)

    # En Odoo un conjunto de un registro es igual a ese registro.
    def __eq__(self, otro):
        if isinstance(otro, Registro):
            return len(self) == 1 and self[0] is otro
        return list.__eq__(self, otro)

    def __ne__(self, otro):
        igual = self.__eq__(otro)
        return igual if igual is NotImplemented else not igual

    __hash__ = None

    def __sub__(self, otro):
        return Filas(r for r in self if r not in list(otro))

    def __or__(self, otro):
        return Filas(list(self) + [r for r in otro if r not in self])

    @property
    def ids(self):
        return [r.id for r in self]

    def exists(self):
        return self

    def sudo(self):
        return self

    def mapped(self, campo):
        valores = [getattr(r, campo) for r in self]
        if not valores or isinstance(valores[0], Registro):
            return Filas(dict((v.id, v) for v in valores).values())
        return valores

    def filtered(self, criterio):
        if isinstance(criterio, str):
            return Filas(r for r in self if getattr(r, criterio))
        return Filas(r for r in self if criterio(r))

    def sorted(self, key=None, reverse=False):
        if isinstance(key, str):
            campo = key
            key = lambda r: getattr(r, campo)
        return Filas(sorted(self, key=key or (lambda r: r.id), reverse=reverse))

    def write(self, valores):
        for r in self:
            r.write(valores)
        return True

    def unlink(self):
        for r in self:
            r.borrado = True
        return True


class Tabla:
    """Doble de un modelo: busca, crea y cuenta sobre una lista en memoria."""

    def __init__(self, registros=(), campos=None, fabrica=Registro, **metodos):
        self.registros, self.campos, self.fabrica = list(registros), campos or {}, fabrica
        self.consultas = []
        self.__dict__.update(metodos)

    @property
    def _fields(self):
        return self.campos

    def sudo(self, *args):
        return self

    def with_context(self, *args, **kwargs):
        return self

    def with_user(self, user):
        return self

    def check_access_rights(self, *args, **kwargs):
        return True

    def search(self, dominio=(), order=None, limit=None, offset=0):
        self.consultas.append(list(dominio))
        filas = [r for r in self.registros if not getattr(r, 'borrado', False) and cumple(r, dominio)]
        for parte in reversed((order or '').split(',')):
            if parte.strip():
                trozos = parte.split()
                campo = trozos[0]
                filas.sort(key=lambda r: (getattr(r, campo, None) is not None, getattr(r, campo, 0)),
                           reverse=trozos[-1].lower() == 'desc')
        filas = filas[offset:]
        return Filas(filas[:limit] if limit else filas)

    def search_count(self, dominio=()):
        return len(self.search(dominio))

    def browse(self, ids=()):
        pedidos = ids if isinstance(ids, (list, tuple)) else [ids]
        filas = Filas(r for r in self.registros if r.id in pedidos)
        if isinstance(ids, (list, tuple)):
            return filas
        return filas[0] if filas else Vacio()

    def create(self, valores):
        if isinstance(valores, list):
            return Filas(self.create(v) for v in valores)
        nuevo = self.fabrica(id=1000 + len(self.registros), **valores)
        self.registros.append(nuevo)
        return nuevo


class Cursor:
    def __init__(self):
        self.sentencias, self.filas = [], []

    def execute(self, sql, parametros=None):
        self.sentencias.append((sql, parametros))

    def fetchall(self):
        return self.filas

    def savepoint(self):
        from contextlib import nullcontext
        return nullcontext()


class Entorno(dict):
    """Doble de env: env['modelo'], env.user, env.ref, env.cr."""

    def __init__(self, tablas=None, user=None, referencias=None, cr=None):
        super().__init__(tablas or {})
        self.user, self.referencias, self.cr = user, referencias or {}, cr or Cursor()
        self.context = {}
        self.su = False

    def ref(self, xmlid, raise_if_not_found=True):
        return self.referencias[xmlid]


def modelo(clase, env, **atributos):
    """Instancia una clase de modelo con un entorno de prueba."""
    objeto = clase.__new__(clase)
    objeto.env = env
    objeto.__dict__.update(atributos)
    return objeto


class Parametros:
    def __init__(self, **valores):
        self.valores = {k.replace('__', '.'): v for k, v in valores.items()}

    def sudo(self):
        return self

    def get_param(self, clave, defecto=False):
        return self.valores.get(clave, defecto)

    def set_param(self, clave, valor):
        self.valores[clave] = valor


def cuerpo(respuesta):
    return json.loads(respuesta.data)
