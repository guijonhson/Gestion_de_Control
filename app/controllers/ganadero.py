from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from app.config.database import db
from app.models import (
    Aplicador,
    Finca,
    Gasto,
    Inventario,
    Parcela,
    Producto,
    RegistroGanadero,
)
from app.utils.permisos import (
    obtener_finca,
    obtener_parcela,
    obtener_registro_ganadero,
)
from app.utils.suscripcion import verificar_limite
from app.utils.validaciones import (
    ErrorValidacion,
    a_decimal,
    a_entero,
    a_fecha,
    validar_largo,
)

bp = Blueprint('ganadero', __name__, url_prefix='/registro-ganadero')

EVENTOS = [
    ('compra_medicina', 'Compra de medicina / insumo'),
    ('vacunacion', 'Vacunación / Desparasitación'),
    ('vitamina', 'Vitamina / Suplementación'),
    ('curacion', 'Curación / Tratamiento'),
]
EVENTOS_LABELS = dict(EVENTOS)

UNIDADES = [
    ('dosis', 'Dosis'),
    ('unidades', 'Unidades'),
    ('ml', 'Mililitros (ml)'),
    ('litros', 'Litros (L)'),
    ('cc', 'Centímetros cúbicos (cc)'),
    ('g', 'Gramos (g)'),
    ('kg', 'Kilogramos (kg)'),
    ('sacos', 'Sacos'),
    ('galones', 'Galones'),
]
UNIDADES_LABELS = dict(UNIDADES)

DESTINOS = [
    ('gasto', 'Enviar a Gastos'),
    ('inventario', 'Descontar del Inventario'),
]
DESTINOS_LABELS = dict(DESTINOS)


def _leer_datos():
    fecha = a_fecha(request.form.get('fecha'), 'La fecha', obligatoria=True)

    id_finca = a_entero(request.form.get('id_finca'), 'La finca', minimo=1)
    finca = obtener_finca(id_finca)

    id_parcela = a_entero(
        request.form.get('id_parcela'),
        'El lote o potrero',
        minimo=1,
        obligatorio=False,
    )
    if id_parcela:
        parcela = obtener_parcela(id_parcela)
        if parcela.id_finca != finca.id:
            raise ErrorValidacion(
                'El lote o potrero no pertenece a la finca seleccionada.'
            )

    grupo_animales = validar_largo(
        request.form.get('grupo_animales'), 100, 'El grupo de animales'
    )

    tipo_evento = (request.form.get('tipo_evento') or '').strip().lower()
    if tipo_evento not in EVENTOS_LABELS:
        raise ErrorValidacion('El tipo de evento no es válido.')

    id_producto = a_entero(
        request.form.get('id_producto'),
        'El producto',
        minimo=1,
        obligatorio=False,
    )
    producto = None
    producto_nombre = validar_largo(
        request.form.get('producto_nombre'), 100, 'La medicina o producto'
    )
    if id_producto:
        producto = Producto.query.get(id_producto)
        if not producto:
            raise ErrorValidacion('El producto seleccionado no existe.')
        producto_nombre = producto.nombre_producto
    if not producto_nombre:
        raise ErrorValidacion('Indica la medicina o producto utilizado.')

    cantidad = a_decimal(
        request.form.get('cantidad'),
        'La cantidad / dosis',
        minimo=0,
        obligatorio=True,
    )
    if cantidad is None or cantidad <= 0:
        raise ErrorValidacion('La cantidad / dosis debe ser mayor que 0.')

    unidad_medida = (request.form.get('unidad_medida') or '').strip().lower()
    if unidad_medida not in UNIDADES_LABELS:
        raise ErrorValidacion('La unidad de medida no es válida.')

    costo = a_decimal(request.form.get('costo'), 'El costo', minimo=0) or 0
    destino_costo = 'ninguno'
    if costo > 0:
        destino_costo = (
            request.form.get('destino_costo') or 'gasto'
        ).strip().lower()
        if destino_costo not in DESTINOS_LABELS:
            raise ErrorValidacion('Selecciona cómo registrar el costo.')

    id_aplicador = a_entero(
        request.form.get('id_aplicador'),
        'El responsable',
        minimo=1,
        obligatorio=False,
    )
    aplicador = None
    responsable = validar_largo(
        request.form.get('responsable'), 100, 'El responsable'
    )
    if id_aplicador:
        aplicador = Aplicador.query.filter_by(
            id=id_aplicador, id_productor=current_user.id_productor
        ).first()
        if not aplicador:
            raise ErrorValidacion('El responsable seleccionado no existe.')
        if not responsable:
            responsable = aplicador.nombre
    if not responsable:
        raise ErrorValidacion(
            'Indica el responsable que compró o aplicó el producto.'
        )

    observaciones = validar_largo(
        request.form.get('observaciones'), 500, 'Las observaciones'
    )

    return {
        'fecha': fecha,
        'id_finca': finca.id,
        'id_parcela': id_parcela,
        'id_producto': producto.id if producto else None,
        'id_aplicador': aplicador.id if aplicador else None,
        'tipo_evento': tipo_evento,
        'producto_nombre': producto_nombre,
        'grupo_animales': grupo_animales,
        'cantidad': cantidad,
        'unidad_medida': unidad_medida,
        'costo': costo,
        'destino_costo': destino_costo,
        'responsable': responsable,
        'observaciones': observaciones,
    }


def _aplicar_costo(registro):
    """Descuenta inventario o crea el gasto según la opción elegida.

    Devuelve un aviso si no se pudo crear el gasto por límite del plan.
    """
    if (
        not registro.costo
        or registro.costo <= 0
        or registro.destino_costo == 'ninguno'
    ):
        return None

    if registro.destino_costo == 'inventario':
        if not registro.id_producto:
            raise ErrorValidacion(
                'Para descontar del inventario selecciona un producto del catálogo.'
            )

        consulta = Inventario.query.filter_by(
            id_producto=registro.id_producto, id_finca=registro.id_finca
        )
        inventario = (
            consulta
            .filter_by(unidad_medida=registro.unidad_medida)
            .order_by(Inventario.cantidad.desc())
            .first()
        )
        if not inventario:
            otro = consulta.first()
            if otro:
                raise ErrorValidacion(
                    'La unidad no coincide con la del inventario ({}). '
                    'Selecciona esa unidad o registra el costo en Gastos.'.format(
                        otro.unidad_medida
                    )
                )
            raise ErrorValidacion(
                'No hay inventario de este producto en la finca. '
                'Registra el costo en Gastos.'
            )
        if (inventario.cantidad or 0) < registro.cantidad:
            raise ErrorValidacion(
                'No hay suficiente stock en inventario para descontar esa cantidad.'
            )

        inventario.cantidad = (inventario.cantidad or 0) - registro.cantidad
        registro.id_inventario = inventario.id
        return None

    puede, mensaje = verificar_limite(current_user, 'gasto')
    if not puede:
        return mensaje

    etiqueta = EVENTOS_LABELS.get(registro.tipo_evento, registro.tipo_evento)
    gasto = Gasto(
        id_finca=registro.id_finca,
        tipo_gasto='otro',
        monto=registro.costo,
        descripcion=(
            f'Registro Ganadero: {etiqueta} - {registro.producto_nombre}'
        ),
        fecha=registro.fecha,
        responsable=registro.responsable,
    )
    db.session.add(gasto)
    db.session.flush()
    registro.id_gasto = gasto.id
    return None


def _contexto_formulario():
    fincas = Finca.query.filter_by(id_productor=current_user.id_productor).all()
    fincas_ids = [f.id for f in fincas]
    parcelas = Parcela.query.filter(Parcela.id_finca.in_(fincas_ids)).all()
    productos = Producto.query.order_by(Producto.nombre_producto).all()
    aplicadores = (
        Aplicador.query
        .filter_by(id_productor=current_user.id_productor)
        .order_by(Aplicador.nombre)
        .all()
    )
    inventarios = Inventario.query.filter(
        Inventario.id_finca.in_(fincas_ids)
    ).all()

    mapa_inventario = {}
    for inv in inventarios:
        clave = f'{inv.id_finca}-{inv.id_producto}'
        actual = mapa_inventario.get(clave)
        if actual is None or (inv.cantidad or 0) > actual['cantidad']:
            mapa_inventario[clave] = {
                'cantidad': float(inv.cantidad or 0),
                'unidad': inv.unidad_medida or '',
            }

    return {
        'fincas': fincas,
        'parcelas': parcelas,
        'productos': productos,
        'aplicadores': aplicadores,
        'eventos': EVENTOS_LABELS,
        'unidades': UNIDADES_LABELS,
        'destinos': DESTINOS_LABELS,
        'inventario': mapa_inventario,
    }


@bp.route('/', strict_slashes=False)
@login_required
def listar():
    fincas = Finca.query.filter_by(id_productor=current_user.id_productor).all()
    fincas_ids = [f.id for f in fincas]
    registros = (
        RegistroGanadero.query
        .filter(RegistroGanadero.id_finca.in_(fincas_ids))
        .order_by(RegistroGanadero.fecha.desc(), RegistroGanadero.id.desc())
        .all()
    )
    total_costo = sum((registro.costo or 0) for registro in registros)
    return render_template(
        'ganadero/listar.html',
        registros=registros,
        eventos=EVENTOS_LABELS,
        total_costo=total_costo,
    )


@bp.route('/crear', methods=['GET', 'POST'])
@login_required
def crear():
    if request.method == 'POST':
        try:
            registro = RegistroGanadero(**_leer_datos())
            db.session.add(registro)
            db.session.flush()
            aviso = _aplicar_costo(registro)
            db.session.commit()
            if aviso:
                flash(
                    'El registro se guardó, pero no se envió a Gastos: '
                    + aviso,
                    'warning',
                )
            flash('Registro ganadero creado exitosamente.', 'success')
            return redirect(url_for('ganadero.listar'))
        except ErrorValidacion as e:
            db.session.rollback()
            flash(str(e), 'danger')

    return render_template(
        'ganadero/crear.html', datos=request.form, **_contexto_formulario()
    )


@bp.route('/ver/<int:id>')
@login_required
def ver(id):
    registro = obtener_registro_ganadero(id)
    return render_template(
        'ganadero/ver.html', registro=registro, eventos=EVENTOS_LABELS
    )


@bp.route('/eliminar/<int:id>', methods=['POST'])
@login_required
def eliminar(id):
    registro = obtener_registro_ganadero(id)

    if registro.id_gasto:
        gasto = db.session.get(Gasto, registro.id_gasto)
        if gasto:
            db.session.delete(gasto)

    if registro.id_inventario and registro.cantidad:
        inventario = db.session.get(Inventario, registro.id_inventario)
        if inventario:
            inventario.cantidad = (inventario.cantidad or 0) + registro.cantidad

    db.session.delete(registro)
    db.session.commit()
    flash('Registro ganadero eliminado exitosamente.', 'success')
    return redirect(url_for('ganadero.listar'))
