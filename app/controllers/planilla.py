from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from app.config.database import db
from app.models import Aplicador, Finca, Gasto, Parcela, Planilla
from app.utils.permisos import obtener_finca, obtener_parcela, obtener_planilla
from app.utils.suscripcion import verificar_limite
from app.utils.validaciones import (
    ErrorValidacion,
    a_decimal,
    a_entero,
    a_fecha,
    validar_largo,
)

bp = Blueprint('planilla', __name__, url_prefix='/planilla')

TIPOS_PAGO = [
    ('jornal', 'Por día / Jornal'),
    ('tarea', 'Por tarea / Contrato'),
    ('hora', 'Por hora'),
]
TIPOS_PAGO_LABELS = dict(TIPOS_PAGO)

ESTADOS = [
    ('pendiente', 'Pendiente'),
    ('pagado', 'Pagado'),
]
ESTADOS_LABELS = dict(ESTADOS)


def _leer_datos():
    fecha = a_fecha(request.form.get('fecha'), 'La fecha', obligatoria=True)
    fecha_fin = a_fecha(request.form.get('fecha_fin'), 'La fecha final')
    if fecha_fin and fecha_fin < fecha:
        raise ErrorValidacion(
            'La fecha final no puede ser anterior a la fecha inicial.'
        )

    id_finca = a_entero(request.form.get('id_finca'), 'La finca', minimo=1)
    finca = obtener_finca(id_finca)

    id_parcela = a_entero(
        request.form.get('id_parcela'), 'La parcela', minimo=1, obligatorio=False
    )
    if id_parcela:
        parcela = obtener_parcela(id_parcela)
        if parcela.id_finca != finca.id:
            raise ErrorValidacion('La parcela no pertenece a la finca seleccionada.')

    id_aplicador = a_entero(
        request.form.get('id_aplicador'), 'El trabajador', minimo=1
    )
    if not Aplicador.query.filter_by(
        id=id_aplicador, id_productor=current_user.id_productor
    ).first():
        raise ErrorValidacion('El trabajador seleccionado no existe.')

    tipo_pago = (request.form.get('tipo_pago') or '').strip().lower()
    if tipo_pago not in TIPOS_PAGO_LABELS:
        raise ErrorValidacion('El tipo de pago no es válido.')

    cantidad = a_decimal(
        request.form.get('cantidad'), 'La cantidad', minimo=0, obligatorio=True
    )
    if cantidad is not None and cantidad <= 0:
        raise ErrorValidacion('La cantidad debe ser mayor que 0.')
    tarifa = a_decimal(
        request.form.get('tarifa'), 'La tarifa unitaria', minimo=0, obligatorio=True
    )

    estado = (request.form.get('estado') or '').strip().lower()
    if estado not in ESTADOS_LABELS:
        raise ErrorValidacion('El estado no es válido.')

    observaciones = validar_largo(
        request.form.get('observaciones'), 500, 'Las observaciones'
    )

    return {
        'fecha': fecha,
        'fecha_fin': fecha_fin,
        'id_finca': finca.id,
        'id_parcela': id_parcela,
        'id_aplicador': id_aplicador,
        'tipo_pago': tipo_pago,
        'cantidad': cantidad,
        'tarifa': tarifa,
        'estado': estado,
        'observaciones': observaciones,
    }


def _sincronizar_gasto(planilla):
    """Crea, actualiza o elimina el gasto de mano de obra de la planilla.

    Devuelve (puede_crear, aviso). Solo se crea un gasto por planilla: si ya
    existe uno vinculado se actualiza en lugar de duplicarlo.
    """
    if planilla.estado != 'pagado' or planilla.total <= 0:
        if planilla.gasto:
            db.session.delete(planilla.gasto)
            planilla.id_gasto = None
        return True, None

    trabajador = planilla.aplicador.nombre if planilla.aplicador else 'Trabajador'
    descripcion = f'Planilla: {trabajador} ({planilla.periodo})'

    if planilla.gasto:
        gasto = planilla.gasto
        gasto.id_finca = planilla.id_finca
        gasto.monto = planilla.total
        gasto.fecha = planilla.fecha
        gasto.descripcion = descripcion
        gasto.responsable = trabajador
        return True, None

    puede, mensaje = verificar_limite(current_user, 'gasto')
    if not puede:
        return False, mensaje

    gasto = Gasto(
        id_finca=planilla.id_finca,
        tipo_gasto='mano_obra',
        monto=planilla.total,
        fecha=planilla.fecha,
        descripcion=descripcion,
        responsable=trabajador,
    )
    db.session.add(gasto)
    db.session.flush()
    planilla.id_gasto = gasto.id
    return True, None


def _contexto_formulario():
    fincas = Finca.query.filter_by(id_productor=current_user.id_productor).all()
    fincas_ids = [f.id for f in fincas]
    parcelas = Parcela.query.filter(Parcela.id_finca.in_(fincas_ids)).all()
    aplicadores = Aplicador.query.filter_by(
        id_productor=current_user.id_productor
    ).order_by(Aplicador.nombre).all()
    return {
        'fincas': fincas,
        'parcelas': parcelas,
        'aplicadores': aplicadores,
        'tipos_pago': TIPOS_PAGO_LABELS,
        'estados': ESTADOS_LABELS,
    }


@bp.route('/', strict_slashes=False)
@login_required
def listar():
    fincas = Finca.query.filter_by(id_productor=current_user.id_productor).all()
    fincas_ids = [f.id for f in fincas]
    planillas = (
        Planilla.query
        .filter(Planilla.id_finca.in_(fincas_ids))
        .order_by(Planilla.fecha.desc())
        .all()
    )
    total_pendiente = sum(p.total for p in planillas if p.estado == 'pendiente')
    total_pagado = sum(p.total for p in planillas if p.estado == 'pagado')
    return render_template(
        'planilla/listar.html',
        planillas=planillas,
        tipos_pago=TIPOS_PAGO_LABELS,
        estados=ESTADOS_LABELS,
        total_pendiente=total_pendiente,
        total_pagado=total_pagado,
    )


@bp.route('/crear', methods=['GET', 'POST'])
@login_required
def crear():
    if request.method == 'POST':
        try:
            datos = _leer_datos()
            planilla = Planilla(**datos)
            db.session.add(planilla)
            db.session.flush()
            _puede, aviso = _sincronizar_gasto(planilla)
            db.session.commit()
            if aviso:
                flash(
                    'La planilla se guardó, pero no se registró el gasto: '
                    + aviso,
                    'warning',
                )
            flash('Registro de planilla creado exitosamente.', 'success')
            return redirect(url_for('planilla.listar'))
        except ErrorValidacion as e:
            db.session.rollback()
            flash(str(e), 'danger')

    return render_template('planilla/crear.html', **_contexto_formulario())


@bp.route('/editar/<int:id>', methods=['GET', 'POST'])
@login_required
def editar(id):
    planilla = obtener_planilla(id)

    if request.method == 'POST':
        try:
            for campo, valor in _leer_datos().items():
                setattr(planilla, campo, valor)
            db.session.flush()
            _puede, aviso = _sincronizar_gasto(planilla)
            db.session.commit()
            if aviso:
                flash(
                    'La planilla se actualizó, pero no se registró el gasto: '
                    + aviso,
                    'warning',
                )
            flash('Planilla actualizada exitosamente.', 'success')
            return redirect(url_for('planilla.listar'))
        except ErrorValidacion as e:
            db.session.rollback()
            flash(str(e), 'danger')

    return render_template(
        'planilla/editar.html',
        planilla=planilla,
        **_contexto_formulario(),
    )


@bp.route('/eliminar/<int:id>', methods=['POST'])
@login_required
def eliminar(id):
    planilla = obtener_planilla(id)
    if planilla.gasto:
        db.session.delete(planilla.gasto)
    db.session.delete(planilla)
    db.session.commit()
    flash('Registro de planilla eliminado.', 'success')
    return redirect(url_for('planilla.listar'))
