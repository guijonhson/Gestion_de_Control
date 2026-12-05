from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from app.config.database import db
from app.models import Cultivo, Finca, Gasto, Parcela, Produccion
from app.utils.permisos import obtener_parcela, obtener_produccion
from app.utils.suscripcion import verificar_limite
from app.utils.validaciones import (
    ErrorValidacion,
    a_decimal,
    a_entero,
    a_fecha,
    limpiar_texto,
    validar_largo,
)

bp = Blueprint('produccion', __name__, url_prefix='/produccion')

UNIDADES = ('kg', 'ton', 'qq', 'unidades', 'lbs')


def _leer_datos():
    id_cultivo = a_entero(request.form.get('id_cultivo'), 'El cultivo', minimo=1)
    if not Cultivo.query.get(id_cultivo):
        raise ErrorValidacion('El cultivo seleccionado no existe.')

    id_parcela = a_entero(request.form.get('id_parcela'), 'La parcela', minimo=1)
    parcela = obtener_parcela(id_parcela)

    fecha = a_fecha(
        request.form.get('fecha_cosecha'), 'La fecha de cosecha', obligatoria=True
    )
    cantidad = a_decimal(
        request.form.get('cantidad'), 'La cantidad', minimo=0, obligatorio=True
    )
    if cantidad is not None and cantidad <= 0:
        raise ErrorValidacion('La cantidad debe ser mayor que 0.')
    unidad = limpiar_texto(request.form.get('unidad_medida')) or 'kg'
    if unidad not in UNIDADES:
        raise ErrorValidacion('La unidad de medida no es válida.')
    precio = a_decimal(
        request.form.get('precio_venta'), 'El precio de venta', minimo=0
    ) or 0
    cantidad_trabajadores = a_entero(
        request.form.get('cantidad_trabajadores'),
        'La cantidad de trabajadores',
        minimo=0,
        obligatorio=False,
    ) or 0
    costo_mano_obra = a_decimal(
        request.form.get('costo_mano_obra'),
        'El costo de mano de obra',
        minimo=0,
    ) or 0
    otros_costos = a_decimal(
        request.form.get('otros_costos'),
        'Los otros costos de cosecha',
        minimo=0,
    ) or 0
    observaciones = validar_largo(
        request.form.get('observaciones'), 500, 'Las observaciones'
    )
    return {
        'id_cultivo': id_cultivo,
        'id_parcela': parcela.id,
        'fecha_cosecha': fecha,
        'cantidad': cantidad,
        'unidad_medida': unidad,
        'precio_venta': precio,
        'cantidad_trabajadores': cantidad_trabajadores,
        'costo_mano_obra': costo_mano_obra,
        'otros_costos': otros_costos,
        'observaciones': observaciones,
    }


def _eliminar_gastos_cosecha(produccion):
    """Quita los gastos generados automáticamente por esta cosecha."""
    for gasto in list(Gasto.query.filter_by(id_produccion=produccion.id).all()):
        db.session.delete(gasto)


def _sincronizar_gastos_cosecha(produccion):
    """Crea o actualiza los gastos vinculados a la cosecha.

    Un gasto de mano de obra y otro de costos varios. Si un monto es cero,
    se elimina el gasto vinculado de ese tipo para no duplicar información.
    """
    parcela = produccion.parcela
    if not parcela or not parcela.finca:
        return

    finca_id = parcela.finca.id
    cultivo_nombre = (
        produccion.cultivo.nombre_cultivo if produccion.cultivo else 'Cosecha'
    )
    existentes = {
        gasto.tipo_gasto: gasto
        for gasto in Gasto.query.filter_by(id_produccion=produccion.id).all()
    }
    detalles = [
        (
            'mano_obra',
            float(produccion.costo_mano_obra or 0),
            f'Cosecha de {cultivo_nombre}: mano de obra',
        ),
        (
            'otro',
            float(produccion.otros_costos or 0),
            f'Cosecha de {cultivo_nombre}: otros costos (sacos/cajas/flete)',
        ),
    ]

    for tipo, monto, descripcion in detalles:
        gasto = existentes.get(tipo)
        if monto > 0:
            if gasto:
                gasto.monto = monto
                gasto.fecha = produccion.fecha_cosecha
                gasto.id_finca = finca_id
                gasto.id_cultivo = produccion.id_cultivo
                gasto.descripcion = descripcion
            else:
                db.session.add(
                    Gasto(
                        id_finca=finca_id,
                        id_cultivo=produccion.id_cultivo,
                        id_produccion=produccion.id,
                        tipo_gasto=tipo,
                        monto=monto,
                        fecha=produccion.fecha_cosecha,
                        descripcion=descripcion,
                        responsable='Automático (cosecha)',
                    )
                )
        elif gasto:
            db.session.delete(gasto)


def _avisar_limite(mensaje):
    flash(
        'La cosecha se guardó, pero no se registraron los gastos: '
        + (mensaje or 'alcanzaste el límite de tu plan.'),
        'warning',
    )


@bp.route('/')
@login_required
def listar():
    fincas = Finca.query.filter_by(id_productor=current_user.id_productor).all()
    fincas_ids = [f.id for f in fincas]
    parcelas = Parcela.query.filter(Parcela.id_finca.in_(fincas_ids)).all()
    parcelas_ids = [p.id for p in parcelas]
    producciones = (
        Produccion.query
        .filter(Produccion.id_parcela.in_(parcelas_ids))
        .order_by(Produccion.fecha_cosecha.desc())
        .all()
    )
    return render_template('produccion/listar.html', producciones=producciones)


@bp.route('/crear', methods=['GET', 'POST'])
@login_required
def crear():
    fincas = Finca.query.filter_by(id_productor=current_user.id_productor).all()
    fincas_ids = [f.id for f in fincas]
    parcelas = Parcela.query.filter(Parcela.id_finca.in_(fincas_ids)).all()
    cultivos = Cultivo.query.order_by(Cultivo.nombre_cultivo).all()

    if request.method == 'POST':
        try:
            datos = _leer_datos()
            activar = bool(request.form.get('registrar_costos_en_gastos'))
            total_costos = (
                float(datos['costo_mano_obra']) + float(datos['otros_costos'])
            )
            puede, aviso = True, None
            if activar and total_costos > 0:
                puede, aviso = verificar_limite(current_user, 'gasto')

            produccion = Produccion(**datos)
            db.session.add(produccion)
            db.session.flush()

            if activar and puede:
                _sincronizar_gastos_cosecha(produccion)
            db.session.commit()

            if aviso:
                _avisar_limite(aviso)
            flash('Producción registrada exitosamente.', 'success')
            return redirect(url_for('produccion.listar'))
        except ErrorValidacion as e:
            db.session.rollback()
            flash(str(e), 'danger')

    return render_template(
        'produccion/crear.html', parcelas=parcelas, cultivos=cultivos
    )


@bp.route('/editar/<int:id>', methods=['GET', 'POST'])
@login_required
def editar(id):
    produccion = obtener_produccion(id)
    fincas = Finca.query.filter_by(id_productor=current_user.id_productor).all()
    fincas_ids = [f.id for f in fincas]
    parcelas = Parcela.query.filter(Parcela.id_finca.in_(fincas_ids)).all()
    cultivos = Cultivo.query.order_by(Cultivo.nombre_cultivo).all()

    if request.method == 'POST':
        try:
            datos = _leer_datos()
            activar = bool(request.form.get('registrar_costos_en_gastos'))
            existentes = Gasto.query.filter_by(
                id_produccion=produccion.id
            ).count()
            total_costos = (
                float(datos['costo_mano_obra']) + float(datos['otros_costos'])
            )
            puede, aviso = True, None
            if activar and not existentes and total_costos > 0:
                puede, aviso = verificar_limite(current_user, 'gasto')

            for campo, valor in datos.items():
                setattr(produccion, campo, valor)
            db.session.flush()

            if activar and puede:
                _sincronizar_gastos_cosecha(produccion)
            elif not activar:
                _eliminar_gastos_cosecha(produccion)
            db.session.commit()

            if aviso:
                _avisar_limite(aviso)
            flash('Producción actualizada exitosamente.', 'success')
            return redirect(url_for('produccion.listar'))
        except ErrorValidacion as e:
            db.session.rollback()
            flash(str(e), 'danger')

    return render_template(
        'produccion/editar.html',
        produccion=produccion,
        parcelas=parcelas,
        cultivos=cultivos,
        costos_registrados=Gasto.query.filter_by(
            id_produccion=produccion.id
        ).count() > 0,
    )


@bp.route('/eliminar/<int:id>', methods=['POST'])
@login_required
def eliminar(id):
    produccion = obtener_produccion(id)
    _eliminar_gastos_cosecha(produccion)
    db.session.delete(produccion)
    db.session.commit()
    flash('Registro de producción eliminado.', 'success')
    return redirect(url_for('produccion.listar'))


@bp.route('/resumen')
@login_required
def resumen():
    fincas = Finca.query.filter_by(id_productor=current_user.id_productor).all()
    fincas_ids = [f.id for f in fincas]
    parcelas = Parcela.query.filter(Parcela.id_finca.in_(fincas_ids)).all()
    parcelas_ids = [p.id for p in parcelas]
    producciones = Produccion.query.filter(
        Produccion.id_parcela.in_(parcelas_ids)
    ).all()

    total_cosechas = len(producciones)
    total_cantidad = sum(float(p.cantidad or 0) for p in producciones)
    total_ingreso = sum(p.ingreso_total for p in producciones)
    total_costos = sum(p.total_costos_cosecha for p in producciones)
    total_ganancia = sum(p.ganancia_neta for p in producciones)

    resumen_cultivos = {}
    for p in producciones:
        cultivo_nombre = p.cultivo.nombre_cultivo if p.cultivo else 'Sin cultivo'
        if cultivo_nombre not in resumen_cultivos:
            resumen_cultivos[cultivo_nombre] = {
                'cultivo': cultivo_nombre,
                'cosechas': 0,
                'cantidad': 0,
                'unidad': p.unidad_medida,
                'ingreso': 0,
                'costos': 0,
                'ganancia': 0,
                'precio_promedio': 0,
            }
        resumen_cultivos[cultivo_nombre]['cosechas'] += 1
        resumen_cultivos[cultivo_nombre]['cantidad'] += float(p.cantidad or 0)
        resumen_cultivos[cultivo_nombre]['ingreso'] += p.ingreso_total
        resumen_cultivos[cultivo_nombre]['costos'] += p.total_costos_cosecha
        resumen_cultivos[cultivo_nombre]['ganancia'] += p.ganancia_neta

    for item in resumen_cultivos.values():
        if item['cantidad'] > 0:
            item['precio_promedio'] = item['ingreso'] / item['cantidad']

    # Resumen por mes (los meses con datos, más recientes primero).
    meses = {}
    for p in producciones:
        if not p.fecha_cosecha:
            continue
        clave = p.fecha_cosecha.strftime('%Y-%m')
        if clave not in meses:
            meses[clave] = {
                'mes': p.fecha_cosecha.strftime('%m/%Y'),
                'cantidad': 0,
                'ingreso': 0,
            }
        meses[clave]['cantidad'] += float(p.cantidad or 0)
        meses[clave]['ingreso'] += p.ingreso_total
    produccion_mensual = sorted(
        meses.values(), key=lambda item: item['mes'][3:] + item['mes'][:2],
        reverse=True,
    )[:6]

    ultimas_cosechas = (
        Produccion.query
        .filter(Produccion.id_parcela.in_(parcelas_ids))
        .order_by(Produccion.fecha_cosecha.desc())
        .limit(5)
        .all()
    )

    return render_template(
        'produccion/resumen.html',
        producciones=producciones,
        total_cosechas=total_cosechas,
        total_cantidad=total_cantidad,
        total_ingreso=total_ingreso,
        total_costos=total_costos,
        total_ganancia=total_ganancia,
        resumen_cultivos=list(resumen_cultivos.values()),
        produccion_mensual=produccion_mensual,
        ultimas_cosechas=ultimas_cosechas,
    )
