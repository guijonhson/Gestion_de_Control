from datetime import date

from app.config.database import db
from app.models import Gasto, Planificacion, Planilla


def _datos_planilla(finca, aplicador, **extra):
    datos = {
        'fecha': date.today().isoformat(),
        'id_finca': str(finca.id),
        'id_aplicador': str(aplicador.id),
        'tipo_pago': 'jornal',
        'cantidad': '2',
        'tarifa': '25',
        'estado': 'pendiente',
    }
    datos.update(extra)
    return datos


def _datos_planificacion(finca, aplicador, **extra):
    datos = {
        'fecha_programada': date.today().isoformat(),
        'id_finca': str(finca.id),
        'tipo_actividad': 'limpieza',
        'descripcion': 'Chapea del lote',
        'id_aplicador': str(aplicador.id),
        'estado': 'pendiente',
    }
    datos.update(extra)
    return datos


def test_planilla_pendiente_calcula_total_sin_gasto(client, fabrica, login):
    usuario = fabrica.productor(correo='planilla-pend@example.com')
    finca = fabrica.finca(usuario.productor)
    aplicador = fabrica.aplicador(usuario.productor)
    login('planilla-pend@example.com')

    respuesta = client.post(
        '/planilla/crear',
        data=_datos_planilla(finca, aplicador),
        follow_redirects=True,
    )

    assert 'creado exitosamente' in respuesta.get_data(as_text=True)
    planilla = Planilla.query.one()
    assert planilla.estado == 'pendiente'
    assert planilla.total == 50
    assert planilla.id_gasto is None
    assert Gasto.query.count() == 0


def test_planilla_pagada_genera_gasto_sin_duplicar(client, fabrica, login):
    usuario = fabrica.productor(correo='planilla-paga@example.com')
    finca = fabrica.finca(usuario.productor)
    aplicador = fabrica.aplicador(usuario.productor)
    login('planilla-paga@example.com')

    client.post(
        '/planilla/crear',
        data=_datos_planilla(finca, aplicador, estado='pagado'),
        follow_redirects=True,
    )

    planilla = Planilla.query.one()
    assert planilla.estado == 'pagado'
    assert planilla.id_gasto is not None
    gasto = Gasto.query.one()
    assert gasto.tipo_gasto == 'mano_obra'
    assert gasto.monto == 50
    assert gasto.id_finca == finca.id
    assert 'Planilla' in gasto.descripcion
    assert gasto.id == planilla.id_gasto

    # Editar manteniendo Pagado actualiza el mismo gasto, sin duplicarlo.
    client.post(
        f'/planilla/editar/{planilla.id}',
        data=_datos_planilla(
            finca, aplicador, estado='pagado', cantidad='3', tarifa='25'
        ),
        follow_redirects=True,
    )

    assert Gasto.query.count() == 1
    gasto = Gasto.query.one()
    assert gasto.monto == 75
    planilla = Planilla.query.one()
    assert planilla.id_gasto == gasto.id
    assert planilla.total == 75


def test_planilla_revertir_a_pendiente_elimina_gasto(client, fabrica, login):
    usuario = fabrica.productor(correo='planilla-revert@example.com')
    finca = fabrica.finca(usuario.productor)
    aplicador = fabrica.aplicador(usuario.productor)
    login('planilla-revert@example.com')

    client.post(
        '/planilla/crear',
        data=_datos_planilla(finca, aplicador, estado='pagado'),
        follow_redirects=True,
    )
    planilla = Planilla.query.one()
    assert Gasto.query.count() == 1

    client.post(
        f'/planilla/editar/{planilla.id}',
        data=_datos_planilla(finca, aplicador, estado='pendiente'),
        follow_redirects=True,
    )

    planilla = Planilla.query.one()
    assert planilla.estado == 'pendiente'
    assert planilla.id_gasto is None
    assert Gasto.query.count() == 0


def test_planilla_eliminar_borra_gasto(client, fabrica, login):
    usuario = fabrica.productor(correo='planilla-del@example.com')
    finca = fabrica.finca(usuario.productor)
    aplicador = fabrica.aplicador(usuario.productor)
    login('planilla-del@example.com')

    client.post(
        '/planilla/crear',
        data=_datos_planilla(finca, aplicador, estado='pagado'),
        follow_redirects=True,
    )
    planilla = Planilla.query.one()

    client.post(
        f'/planilla/eliminar/{planilla.id}',
        follow_redirects=True,
    )

    assert Planilla.query.count() == 0
    assert Gasto.query.count() == 0


def test_planilla_rechaza_parcela_de_otra_finca(client, fabrica, login):
    usuario = fabrica.productor(correo='planilla-finca@example.com')
    finca = fabrica.finca(usuario.productor)
    otra_finca = fabrica.finca(usuario.productor)
    parcela_otra = fabrica.parcela(otra_finca)
    aplicador = fabrica.aplicador(usuario.productor)
    login('planilla-finca@example.com')

    respuesta = client.post(
        '/planilla/crear',
        data=_datos_planilla(
            finca, aplicador, id_parcela=str(parcela_otra.id)
        ),
        follow_redirects=True,
    )

    assert 'no pertenece a la finca' in respuesta.get_data(as_text=True)
    assert Planilla.query.count() == 0


def test_planificacion_crud_completo(client, fabrica, login):
    usuario = fabrica.productor(correo='planificacion-crud@example.com')
    finca = fabrica.finca(usuario.productor)
    aplicador = fabrica.aplicador(usuario.productor)
    login('planificacion-crud@example.com')

    respuesta = client.post(
        '/planificacion/crear',
        data=_datos_planificacion(finca, aplicador),
        follow_redirects=True,
    )
    assert 'planificada exitosamente' in respuesta.get_data(as_text=True)

    tarea = Planificacion.query.one()
    assert tarea.estado == 'pendiente'
    assert tarea.tipo_actividad == 'limpieza'
    assert tarea.descripcion == 'Chapea del lote'

    client.post(
        f'/planificacion/editar/{tarea.id}',
        data=_datos_planificacion(
            finca,
            aplicador,
            descripcion='Chapea terminada',
            estado='cancelada',
        ),
        follow_redirects=True,
    )

    tarea = Planificacion.query.one()
    assert tarea.descripcion == 'Chapea terminada'
    assert tarea.estado == 'cancelada'

    client.post(
        f'/planificacion/eliminar/{tarea.id}',
        follow_redirects=True,
    )
    assert Planificacion.query.count() == 0


def test_planificacion_completar_precarga_registro(client, fabrica, login):
    usuario = fabrica.productor(correo='planificacion-comp@example.com')
    finca = fabrica.finca(usuario.productor)
    parcela = fabrica.parcela(finca)
    aplicador = fabrica.aplicador(usuario.productor)
    login('planificacion-comp@example.com')

    client.post(
        '/planificacion/crear',
        data=_datos_planificacion(
            finca,
            aplicador,
            id_parcela=str(parcela.id),
            tipo_actividad='limpieza',
            descripcion='Chapea del lote norte',
        ),
        follow_redirects=True,
    )
    tarea = Planificacion.query.one()

    respuesta = client.post(
        f'/planificacion/completar/{tarea.id}',
        follow_redirects=False,
    )

    assert respuesta.status_code == 302
    destino = respuesta.headers['Location']
    assert '/registros/crear' in destino
    assert f'id_parcela={parcela.id}' in destino
    assert f'id_aplicador={aplicador.id}' in destino
    assert 'tipo_control=limpieza' in destino
    assert Planificacion.query.one().estado == 'completada'

    formulario = client.get(destino)
    assert formulario.status_code == 200
    html = formulario.get_data(as_text=True)
    assert 'Chapea del lote norte' in html
    assert f'value="{date.today().isoformat()}"' in html
    assert f'value="{parcela.id}" selected' in html
    assert f'value="{aplicador.id}" selected' in html
