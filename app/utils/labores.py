"""Tipos de labor agrícola y métodos de limpieza.

Centraliza las etiquetas y los alias para que el formulario, las tablas y los
reportes muestren siempre el mismo texto, incluso con registros antiguos que
guardaron valores como ``Herbicida`` o ``control_maleza``.
"""

TIPOS_LABOR = [
    ('fertilizacion', 'Fertilización'),
    ('fumigacion', 'Fumigación / Control'),
    ('limpieza', 'Limpieza / Chapea'),
    ('siembra', 'Siembra'),
]

TIPOS_LABOR_LABELS = dict(TIPOS_LABOR)
# Valores usados por versiones anteriores de la aplicación.
TIPOS_LABOR_LABELS.update({
    'herbicida': 'Fumigación / Control',
    'fungicida': 'Fumigación / Control',
    'insecticida': 'Fumigación / Control',
    'control_maleza': 'Limpieza / Chapea',
    'control de maleza': 'Limpieza / Chapea',
    'otro': 'Otro',
})

# Alias aceptados al guardar (incluye etiquetas visibles y valores antiguos).
ALIAS_TIPOS = {
    'fertilizacion': 'fertilizacion',
    'fertilización': 'fertilizacion',
    'fumigacion': 'fumigacion',
    'fumigación': 'fumigacion',
    'fumigación / control': 'fumigacion',
    'fumigacion / control': 'fumigacion',
    'limpieza': 'limpieza',
    'limpieza / chapea': 'limpieza',
    'siembra': 'siembra',
    'herbicida': 'fumigacion',
    'fungicida': 'fumigacion',
    'insecticida': 'fumigacion',
    'control_maleza': 'limpieza',
    'control de maleza': 'limpieza',
    'otro': 'otro',
}

METODOS_LIMPIEZA = [
    ('machete', 'Machete (Manual)'),
    ('motoguadana', 'Moto-guadaña / Máquina'),
    ('tractor', 'Tractor / Chapeadora'),
    ('herbicida', 'Herbicida'),
]

METODOS_LIMPIEZA_LABELS = dict(METODOS_LIMPIEZA)
ALIAS_METODOS = {
    'machete': 'machete',
    'machete (manual)': 'machete',
    'motoguadana': 'motoguadana',
    'moto-guadaña / máquina': 'motoguadana',
    'moto-guadana / maquina': 'motoguadana',
    'tractor': 'tractor',
    'tractor / chapeadora': 'tractor',
    'herbicida': 'herbicida',
}


def _texto(valor):
    if valor is None:
        return ''
    return ' '.join(str(valor).split())


def normalizar_tipo(valor):
    """Devuelve la clave canónica del tipo de labor."""
    texto = _texto(valor)
    return ALIAS_TIPOS.get(texto.lower(), texto.lower())


def normalizar_metodo(valor):
    """Devuelve la clave canónica del método / herramienta."""
    texto = _texto(valor)
    return ALIAS_METODOS.get(texto.lower(), texto.lower())


def es_limpieza(valor):
    """True si el tipo de labor es limpieza / chapea."""
    return normalizar_tipo(valor) == 'limpieza'


def etiqueta_labor(valor):
    if not valor:
        return '-'
    clave = _texto(valor).lower()
    return TIPOS_LABOR_LABELS.get(clave, _texto(valor))


def etiqueta_metodo(valor):
    if not valor:
        return '-'
    clave = _texto(valor).lower()
    return METODOS_LIMPIEZA_LABELS.get(clave, _texto(valor))
