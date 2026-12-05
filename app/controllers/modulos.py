from flask import Blueprint, render_template
from flask_login import login_required

bp = Blueprint('modulos', __name__)


def _proximamente(titulo, icono, descripcion):
    return render_template(
        'modulos/proximamente.html',
        titulo=titulo,
        icono=icono,
        descripcion=descripcion,
    )


@bp.route('/planificacion')
@login_required
def planificacion():
    return _proximamente(
        'Planificación',
        'bi-calendar-check',
        'Aquí podrás planificar siembras, ciclos y tareas del cultivo.',
    )


@bp.route('/registro-ganadero')
@login_required
def registro_ganadero():
    return _proximamente(
        'Registro Ganadero',
        'bi-clipboard2-pulse',
        'Aquí podrás registrar el manejo del ganado: alimentación, sanidad y producción.',
    )


@bp.route('/planilla')
@login_required
def planilla():
    return _proximamente(
        'Planilla',
        'bi-file-earmark-spreadsheet',
        'Aquí podrás gestionar la planilla del personal y los pagos.',
    )
