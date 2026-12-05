from flask import Blueprint, render_template, request
from flask_login import current_user, login_required

from app.config.database import db
from app.models import (
    Cultivo,
    Finca,
    Inventario,
    Parcela,
    ParcelaAgricola,
    Producto,
    RegistroAgricola,
)

bp = Blueprint('reportes', __name__, url_prefix='/reportes')


def _id_opcional(valor):
    """Convierte un id del formulario; ignora valores vacíos o inválidos."""
    try:
        return int(valor) if valor else None
    except (TypeError, ValueError):
        return None


def _filtros_del_productor():
    """Cultivos, productos y parcelas que pertenecen al productor logueado.

    Los cultivos salen de sus parcelas y de sus registros agrícolas.
    Los productos salen de su inventario (compras) y de sus registros.
    """
    fincas_ids = [
        finca.id
        for finca in Finca.query.filter_by(id_productor=current_user.id_productor)
    ]
    parcelas = (
        Parcela.query
        .filter(Parcela.id_finca.in_(fincas_ids))
        .order_by(Parcela.numero_parcela)
        .all()
    )
    parcelas_ids = [parcela.id for parcela in parcelas]

    cultivos_ids = set()
    if parcelas_ids:
        cultivos_ids.update(
            id_cultivo
            for (id_cultivo,) in db.session.query(ParcelaAgricola.id_cultivo).filter(
                ParcelaAgricola.id_parcela.in_(parcelas_ids),
                ParcelaAgricola.id_cultivo.isnot(None),
            )
        )
        cultivos_ids.update(
            id_cultivo
            for (id_cultivo,) in db.session.query(RegistroAgricola.id_cultivo).filter(
                RegistroAgricola.id_parcela.in_(parcelas_ids)
            )
        )

    productos_ids = set()
    if fincas_ids:
        productos_ids.update(
            id_producto
            for (id_producto,) in db.session.query(Inventario.id_producto).filter(
                Inventario.id_finca.in_(fincas_ids)
            )
        )
    if parcelas_ids:
        productos_ids.update(
            id_producto
            for (id_producto,) in db.session.query(
                RegistroAgricola.id_producto
            ).filter(RegistroAgricola.id_parcela.in_(parcelas_ids))
        )

    cultivos = []
    if cultivos_ids:
        cultivos = (
            Cultivo.query
            .filter(Cultivo.id.in_(cultivos_ids))
            .order_by(Cultivo.nombre_cultivo)
            .all()
        )

    productos = []
    if productos_ids:
        productos = (
            Producto.query
            .filter(Producto.id.in_(productos_ids))
            .order_by(Producto.nombre_producto)
            .all()
        )

    return {
        'cultivos': cultivos,
        'productos': productos,
        'parcelas': parcelas,
    }


@bp.route('/')
@login_required
def index():
    return render_template('reportes/index.html', **_filtros_del_productor())


@bp.route('/buscar', methods=['POST'])
@login_required
def buscar():
    filtros = _filtros_del_productor()
    parcelas_ids = [parcela.id for parcela in filtros['parcelas']]

    query = RegistroAgricola.query.filter(
        RegistroAgricola.id_parcela.in_(parcelas_ids)
    )

    id_cultivo = _id_opcional(request.form.get('id_cultivo'))
    id_producto = _id_opcional(request.form.get('id_producto'))
    id_parcela = _id_opcional(request.form.get('id_parcela'))

    if id_cultivo:
        query = query.filter(RegistroAgricola.id_cultivo == id_cultivo)
    if id_producto:
        query = query.filter(RegistroAgricola.id_producto == id_producto)
    if id_parcela:
        query = query.filter(RegistroAgricola.id_parcela == id_parcela)

    registros = query.order_by(RegistroAgricola.fecha.desc()).all()

    return render_template(
        'reportes/resultados.html',
        registros=registros,
        **filtros,
    )


@bp.route('/resumen')
@login_required
def resumen():
    fincas = Finca.query.filter_by(id_productor=current_user.id_productor).all()
    fincas_ids = [f.id for f in fincas]
    parcelas = Parcela.query.filter(Parcela.id_finca.in_(fincas_ids)).all()
    parcelas_ids = [p.id for p in parcelas]

    total_registros = RegistroAgricola.query.filter(
        RegistroAgricola.id_parcela.in_(parcelas_ids)
    ).count()

    registros_por_cultivo = []
    for cultivo in Cultivo.query.all():
        count = RegistroAgricola.query.filter(
            RegistroAgricola.id_parcela.in_(parcelas_ids),
            RegistroAgricola.id_cultivo == cultivo.id
        ).count()
        if count > 0:
            registros_por_cultivo.append((cultivo.nombre_cultivo, count))

    registros_por_producto = []
    for producto in Producto.query.all():
        count = RegistroAgricola.query.filter(
            RegistroAgricola.id_parcela.in_(parcelas_ids),
            RegistroAgricola.id_producto == producto.id
        ).count()
        if count > 0:
            registros_por_producto.append(
                (producto.nombre_producto, producto.tipo_producto, count)
            )

    return render_template(
        'reportes/resumen.html',
        total_registros=total_registros,
        registros_por_cultivo=registros_por_cultivo,
        registros_por_producto=registros_por_producto,
    )
