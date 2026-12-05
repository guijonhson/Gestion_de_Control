from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from app.config.database import db
from app.models import Aplicador, Finca, Parcela, Planificacion
from app.utils.permisos import (
    obtener_finca,
    obtener_parcela,
    obtener_planificacion,
)
from app.utils.validaciones import (
    ErrorValidacion,
    a_entero,
    a_fecha,
    validar_largo,
)

bp = Blueprint('planificacion', __name__, url_prefix='/planificacion')

ACTIVIDADES = [
    ('fertilizacion', 'Fertilización'),
    ('fumigacion', 'Fumigación / Control'),
    ('limpieza', 'Limpieza / Chapea'),
    ('siembra', 'Siembra'),
    ('cosecha', 'Cosecha'),
    ('otro', 'Otra actividad'),
]
ACTIVIDADES_LABELS = dict(ACTIVIDADES)

# Actividades que se pueden precargar en el Registro Agrícola.
ACTIVIDAD_A_LABOR = {
    'fertilizacion': 'fertilizacion',
    'fumigacion': 'fumigacion',
    'limpieza': 'limpieza',
    'siembra': 'siembra',
}

ESTADOS = [
    ('pendiente', 'Pendiente'),
    ('completada', 'Completada'),
    ('cancelada', 'Cancelada'),
]
ESTADOS_LABELS = dict(ESTADOS)


def _leer_datos():
    fecha_programada = a_fecha(
        request.form.get('fecha_programada'),
        'La fecha programada',
        obligatoria=True,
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

    tipo_actividad = (request.form.get('tipo_actividad') or '').strip().lower()
    if tipo_actividad not in ACTIVIDADES_LABELS:
        raise ErrorValidacion('El tipo de actividad no es válido.')

    descripcion = validar_largo(
        request.form.get('descripcion'), 500, 'La descripción', obligatorio=True
    )

    id_aplicador = a_entero(
        request.form.get('id_aplicador'), 'El responsable', minimo=1
    )
    if not Aplicador.query.filter_by(
        id=id_aplicador, id_productor=current_user.id_productor
    ).first():
        raise ErrorValidacion('El responsable seleccionado no existe.')

    estado = (request.form.get('estado') or 'pendiente').strip().lower()
    if estado not in ESTADOS_LABELS:
        raise ErrorValidacion('El estado no es válido.')

    return {
        'fecha_programada': fecha_programada,
        'id_finca': finca.id,
        'id_parcela': id_parcela,
        'tipo_actividad': tipo_actividad,
        'descripcion': descripcion,
        'id_aplicador': id_aplicador,
        'estado': estado,
    }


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
        'actividades': ACTIVIDADES_LABELS,
        'estados': ESTADOS_LABELS,
    }


@bp.route('/', strict_slashes=False)
@login_required
def listar():
    fincas = Finca.query.filter_by(id_productor=current_user.id_productor).all()
    fincas_ids = [f.id for f in fincas]
    planificaciones = (
        Planificacion.query
        .filter(Planificacion.id_finca.in_(fincas_ids))
        .order_by(Planificacion.fecha_programada.desc())
        .all()
    )
    return render_template(
        'planificacion/listar.html',
        planificaciones=planificaciones,
        actividades=ACTIVIDADES_LABELS,
        estados=ESTADOS_LABELS,
    )


@bp.route('/crear', methods=['GET', 'POST'])
@login_required
def crear():
    if request.method == 'POST':
        try:
            db.session.add(Planificacion(**_leer_datos()))
            db.session.commit()
            flash('Tarea planificada exitosamente.', 'success')
            return redirect(url_for('planificacion.listar'))
        except ErrorValidacion as e:
            db.session.rollback()
            flash(str(e), 'danger')

    return render_template('planificacion/crear.html', **_contexto_formulario())


@bp.route('/editar/<int:id>', methods=['GET', 'POST'])
@login_required
def editar(id):
    planificacion = obtener_planificacion(id)

    if request.method == 'POST':
        try:
            for campo, valor in _leer_datos().items():
                setattr(planificacion, campo, valor)
            db.session.commit()
            flash('Tarea actualizada exitosamente.', 'success')
            return redirect(url_for('planificacion.listar'))
        except ErrorValidacion as e:
            db.session.rollback()
            flash(str(e), 'danger')

    return render_template(
        'planificacion/editar.html',
        planificacion=planificacion,
        **_contexto_formulario(),
    )


@bp.route('/completar/<int:id>', methods=['POST'])
@login_required
def completar(id):
    """Marca la tarea como completada y precarga el Registro Agrícola."""
    planificacion = obtener_planificacion(id)
    planificacion.estado = 'completada'
    db.session.commit()

    parametros = {}
    if planificacion.fecha_programada:
        parametros['fecha'] = planificacion.fecha_programada.isoformat()
    if planificacion.id_parcela:
        parametros['id_parcela'] = planificacion.id_parcela
    if planificacion.id_aplicador:
        parametros['id_aplicador'] = planificacion.id_aplicador
    tipo_labor = ACTIVIDAD_A_LABOR.get(planificacion.tipo_actividad)
    if tipo_labor:
        parametros['tipo_control'] = tipo_labor
    if planificacion.descripcion:
        parametros['observaciones'] = (
            f'Planificación: {planificacion.descripcion}'
        )[:500]

    flash(
        'Tarea completada. Revisa los datos precargados y guarda el registro.',
        'success',
    )
    return redirect(url_for('registros.crear', **parametros))


@bp.route('/eliminar/<int:id>', methods=['POST'])
@login_required
def eliminar(id):
    planificacion = obtener_planificacion(id)
    db.session.delete(planificacion)
    db.session.commit()
    flash('Tarea eliminada exitosamente.', 'success')
    return redirect(url_for('planificacion.listar'))
