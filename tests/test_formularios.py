from datetime import date

from app.config.database import db
from app.models import (
    Aplicador,
    Cultivo,
    Finca,
    Gasto,
    Parcela,
    ParcelaAgricola,
    Produccion,
    RegistroAgricola,
)


def test_finca_rechaza_nombre_demasiado_largo(client, fabrica, login):
    fabrica.productor(correo='form-finca@example.com')
    login('form-finca@example.com')

    respuesta = client.post(
        '/fincas/crear',
        data={'nombre_finca': 'x' * 101, 'area_total': '1'},
        follow_redirects=True,
    )
    assert 'no puede superar 100' in respuesta.get_data(as_text=True)
    assert Finca.query.count() == 0


def test_finca_rechaza_area_negativa(client, fabrica, login):
    fabrica.productor(correo='form-area@example.com')
    login('form-area@example.com')

    respuesta = client.post(
        '/fincas/crear',
        data={'nombre_finca': 'Finca', 'area_total': '-5'},
        follow_redirects=True,
    )
    assert 'no puede ser negativo' in respuesta.get_data(as_text=True)
    assert Finca.query.count() == 0


def test_parcela_crear_guarda_densidad(client, fabrica, login):
    usuario = fabrica.productor(correo='form-parcela@example.com')
    finca = fabrica.finca(usuario.productor, 'Finca')
    cultivo = Cultivo.query.first()
    login('form-parcela@example.com')

    respuesta = client.post(
        '/parcelas/crear',
        data={
            'id_finca': str(finca.id),
            'numero_parcela': 'P1',
            'area': '1',
            'tipo_uso': 'agricola',
            'id_cultivo': str(cultivo.id),
            'densidad_plantas_ha': '4500',
        },
        follow_redirects=True,
    )

    assert respuesta.status_code == 200
    parcela = Parcela.query.filter_by(numero_parcela='P1').first()
    assert parcela is not None
    detalle = ParcelaAgricola.query.filter_by(id_parcela=parcela.id).first()
    assert detalle is not None
    assert detalle.densidad_plantas_ha == 4500
    assert parcela.cultivo_actual == cultivo.nombre_cultivo


def test_parcela_editar_actualiza_densidad(client, fabrica, login):
    usuario = fabrica.productor(correo='form-parcela-editar@example.com')
    finca = fabrica.finca(usuario.productor, 'Finca')
    parcela = fabrica.parcela(finca, 'P1')
    cultivo = Cultivo.query.first()
    login('form-parcela-editar@example.com')

    def editar(densidad):
        return client.post(
            f'/parcelas/editar/{parcela.id}',
            data={
                'id_finca': str(finca.id),
                'numero_parcela': 'P1-editada',
                'area': '3',
                'tipo_uso': 'agricola',
                'id_cultivo': str(cultivo.id),
                'densidad_plantas_ha': densidad,
            },
            follow_redirects=True,
        )

    respuesta = editar('3200')
    assert respuesta.status_code == 200
    assert 'actualizada' in respuesta.get_data(as_text=True)

    db.session.expire_all()
    parcela = db.session.get(Parcela, parcela.id)
    assert parcela.numero_parcela == 'P1-editada'
    detalle = ParcelaAgricola.query.filter_by(id_parcela=parcela.id).first()
    assert detalle is not None
    assert detalle.densidad_plantas_ha == 3200

    # La densidad se puede volver a editar.
    respuesta = editar('5000')
    assert respuesta.status_code == 200

    db.session.expire_all()
    detalle = ParcelaAgricola.query.filter_by(id_parcela=parcela.id).first()
    assert detalle.densidad_plantas_ha == 5000


def test_parcela_rechaza_finca_ajena(client, fabrica, login):
    usuario1 = fabrica.productor(correo='form-p1@example.com')
    usuario2 = fabrica.productor(correo='form-p2@example.com')
    fabrica.finca(usuario1.productor, 'Finca 1')
    finca2 = fabrica.finca(usuario2.productor, 'Finca 2')
    login('form-p1@example.com')

    respuesta = client.post(
        '/parcelas/crear',
        data={
            'id_finca': str(finca2.id),
            'numero_parcela': 'P1',
            'area': '1',
            'tipo_uso': 'agricola',
        },
    )
    assert respuesta.status_code == 404


def test_gasto_rechaza_monto_negativo(client, fabrica, login):
    usuario = fabrica.productor(correo='form-gasto@example.com')
    finca = fabrica.finca(usuario.productor)
    login('form-gasto@example.com')

    respuesta = client.post(
        '/gastos/crear',
        data={
            'tipo_gasto': 'semilla',
            'id_finca': str(finca.id),
            'monto': '-10',
            'fecha': date.today().isoformat(),
        },
        follow_redirects=True,
    )
    assert 'no puede ser negativo' in respuesta.get_data(as_text=True)
    assert Gasto.query.count() == 0


def test_inventario_rechaza_cantidad_negativa(client, fabrica, login):
    usuario = fabrica.productor(correo='form-inv@example.com')
    finca = fabrica.finca(usuario.productor)
    producto = fabrica.producto()
    login('form-inv@example.com')

    respuesta = client.post(
        '/inventario/crear',
        data={
            'id_producto': str(producto.id),
            'id_finca': str(finca.id),
            'cantidad': '-1',
            'unidad_medida': 'kg',
        },
        follow_redirects=True,
    )
    assert 'no puede ser negativo' in respuesta.get_data(as_text=True)


def test_produccion_rechaza_cantidad_cero(client, fabrica, login):
    usuario = fabrica.productor(correo='form-prod@example.com')
    finca = fabrica.finca(usuario.productor)
    parcela = fabrica.parcela(finca)
    login('form-prod@example.com')

    respuesta = client.post(
        '/produccion/crear',
        data={
            'id_cultivo': str(Cultivo.query.first().id),
            'id_parcela': str(parcela.id),
            'fecha_cosecha': date.today().isoformat(),
            'cantidad': '0',
            'unidad_medida': 'kg',
        },
        follow_redirects=True,
    )
    assert 'mayor que 0' in respuesta.get_data(as_text=True)


def test_registro_rechaza_selects_invalidos(client, fabrica, login):
    usuario = fabrica.productor(correo='form-reg@example.com')
    finca = fabrica.finca(usuario.productor)
    parcela = fabrica.parcela(finca)
    login('form-reg@example.com')

    respuesta = client.post(
        '/registros/crear',
        data={
            'fecha': date.today().isoformat(),
            'id_cultivo': '999999',
            'id_producto': '999999',
            'id_parcela': str(parcela.id),
            'id_aplicador': '999999',
            'tipo_control': 'Herbicida',
        },
        follow_redirects=True,
    )
    texto = respuesta.get_data(as_text=True)
    assert 'no existe' in texto


def test_creacion_valida_completa(client, fabrica, login, app):
    usuario = fabrica.productor(correo='form-ok@example.com')
    login('form-ok@example.com')

    respuesta = client.post(
        '/fincas/crear',
        data={
            'nombre_finca': '  Finca   Nueva  ',
            'ubicacion': '  Panamá  ',
            'area_total': '12.5',
            'rubro': '  ganadería  ',
        },
        follow_redirects=True,
    )
    assert respuesta.status_code == 200
    finca = Finca.query.first()
    assert finca.nombre_finca == 'Finca Nueva'
    assert finca.ubicacion == 'Panamá'
    assert finca.rubro == 'ganadería'
    assert finca.area_total == 12.5


# ---------------------------------------------------------------------------
# Registro Agrícola: tipos de labor y limpieza / chapea
# ---------------------------------------------------------------------------

def _datos_registro(parcela, aplicador, **extra):
    datos = {
        'fecha': date.today().isoformat(),
        'id_cultivo': str(Cultivo.query.first().id),
        'id_parcela': str(parcela.id),
        'id_aplicador': str(aplicador.id),
    }
    datos.update(extra)
    return datos


def test_registro_limpieza_guarda_metodo_sin_producto(client, fabrica, login):
    usuario = fabrica.productor(correo='form-limpieza@example.com')
    finca = fabrica.finca(usuario.productor)
    parcela = fabrica.parcela(finca)
    aplicador = fabrica.aplicador(usuario.productor)
    login('form-limpieza@example.com')

    respuesta = client.post(
        '/registros/crear',
        data=_datos_registro(
            parcela,
            aplicador,
            tipo_control='limpieza',
            metodo_herramienta='machete',
            costo_jornales='75.50',
        ),
        follow_redirects=True,
    )

    texto = respuesta.get_data(as_text=True)
    assert 'creado exitosamente' in texto
    assert 'Machete (Manual)' in texto
    registro = RegistroAgricola.query.one()
    assert registro.tipo_control == 'limpieza'
    assert registro.id_producto is None
    assert registro.dosis is None
    assert registro.metodo_herramienta == 'machete'
    assert registro.costo_jornales == 75.5


def test_registro_limpieza_exige_metodo(client, fabrica, login):
    usuario = fabrica.productor(correo='form-limpieza2@example.com')
    finca = fabrica.finca(usuario.productor)
    parcela = fabrica.parcela(finca)
    aplicador = fabrica.aplicador(usuario.productor)
    login('form-limpieza2@example.com')

    respuesta = client.post(
        '/registros/crear',
        data=_datos_registro(
            parcela, aplicador, tipo_control='limpieza', metodo_herramienta=''
        ),
        follow_redirects=True,
    )

    assert 'método o herramienta' in respuesta.get_data(as_text=True)
    assert RegistroAgricola.query.count() == 0


def test_registro_acepta_tipo_antiguo(client, fabrica, login):
    usuario = fabrica.productor(correo='form-legacy@example.com')
    finca = fabrica.finca(usuario.productor)
    parcela = fabrica.parcela(finca)
    aplicador = fabrica.aplicador(usuario.productor)
    producto = fabrica.producto()
    login('form-legacy@example.com')

    respuesta = client.post(
        '/registros/crear',
        data=_datos_registro(
            parcela,
            aplicador,
            tipo_control='Herbicida',
            id_producto=str(producto.id),
            dosis='1 L/ha',
        ),
        follow_redirects=True,
    )

    assert 'creado exitosamente' in respuesta.get_data(as_text=True)
    registro = RegistroAgricola.query.one()
    assert registro.tipo_control == 'fumigacion'
    assert registro.id_producto == producto.id


# ---------------------------------------------------------------------------
# Producción: costos de cosecha y gastos automáticos
# ---------------------------------------------------------------------------

def _datos_produccion(parcela, **extra):
    datos = {
        'id_cultivo': str(Cultivo.query.first().id),
        'id_parcela': str(parcela.id),
        'fecha_cosecha': date.today().isoformat(),
        'cantidad': '100',
        'unidad_medida': 'kg',
        'precio_venta': '2',
    }
    datos.update(extra)
    return datos


def test_produccion_calcula_costos_y_ganancia(client, fabrica, login):
    usuario = fabrica.productor(correo='form-costos@example.com')
    finca = fabrica.finca(usuario.productor)
    parcela = fabrica.parcela(finca)
    login('form-costos@example.com')

    respuesta = client.post(
        '/produccion/crear',
        data=_datos_produccion(
            parcela,
            cantidad_trabajadores='3',
            costo_mano_obra='50',
            otros_costos='20',
        ),
        follow_redirects=True,
    )

    assert 'Producción registrada exitosamente' in respuesta.get_data(as_text=True)
    produccion = Produccion.query.one()
    assert produccion.cantidad_trabajadores == 3
    assert produccion.ingreso_total == 200
    assert produccion.total_costos_cosecha == 70
    assert produccion.ganancia_neta == 130
    # Sin marcar el checkbox no se crean gastos.
    assert Gasto.query.count() == 0


def test_produccion_registra_gastos_automaticos(client, fabrica, login):
    usuario = fabrica.productor(correo='form-gastos-auto@example.com')
    finca = fabrica.finca(usuario.productor)
    parcela = fabrica.parcela(finca)
    login('form-gastos-auto@example.com')

    client.post(
        '/produccion/crear',
        data=_datos_produccion(
            parcela,
            costo_mano_obra='50',
            otros_costos='20',
            registrar_costos_en_gastos='1',
        ),
        follow_redirects=True,
    )

    produccion = Produccion.query.one()
    gastos = Gasto.query.filter_by(id_produccion=produccion.id).all()
    assert len(gastos) == 2
    montos = {g.tipo_gasto: g.monto for g in gastos}
    assert montos == {'mano_obra': 50.0, 'otro': 20.0}
    assert all(g.id_finca == finca.id for g in gastos)


def test_produccion_editar_sin_checkbox_elimina_gastos(client, fabrica, login):
    usuario = fabrica.productor(correo='form-gastos-edit@example.com')
    finca = fabrica.finca(usuario.productor)
    parcela = fabrica.parcela(finca)
    login('form-gastos-edit@example.com')

    client.post(
        '/produccion/crear',
        data=_datos_produccion(
            parcela,
            costo_mano_obra='50',
            otros_costos='20',
            registrar_costos_en_gastos='1',
        ),
        follow_redirects=True,
    )
    produccion = Produccion.query.one()
    assert Gasto.query.count() == 2

    client.post(
        f'/produccion/editar/{produccion.id}',
        data=_datos_produccion(
            parcela,
            costo_mano_obra='50',
            otros_costos='20',
        ),
        follow_redirects=True,
    )

    assert Gasto.query.filter_by(id_produccion=produccion.id).count() == 0


def test_produccion_eliminar_borra_gastos_automaticos(client, fabrica, login):
    usuario = fabrica.productor(correo='form-gastos-del@example.com')
    finca = fabrica.finca(usuario.productor)
    parcela = fabrica.parcela(finca)
    login('form-gastos-del@example.com')

    client.post(
        '/produccion/crear',
        data=_datos_produccion(
            parcela,
            costo_mano_obra='50',
            otros_costos='20',
            registrar_costos_en_gastos='1',
        ),
        follow_redirects=True,
    )
    produccion = Produccion.query.one()

    client.post(
        f'/produccion/eliminar/{produccion.id}',
        follow_redirects=True,
    )

    assert Produccion.query.count() == 0
    assert Gasto.query.count() == 0


def test_produccion_listar_y_resumen_renderizan(client, fabrica, login):
    usuario = fabrica.productor(correo='form-prod-render@example.com')
    finca = fabrica.finca(usuario.productor)
    parcela = fabrica.parcela(finca)
    login('form-prod-render@example.com')

    client.post(
        '/produccion/crear',
        data=_datos_produccion(
            parcela,
            costo_mano_obra='50',
            otros_costos='20',
            registrar_costos_en_gastos='1',
        ),
        follow_redirects=True,
    )

    listado = client.get('/produccion/')
    assert listado.status_code == 200
    texto = listado.get_data(as_text=True)
    assert 'Ganancia Neta' in texto
    assert parcela.numero_parcela in texto

    resumen = client.get('/produccion/resumen')
    assert resumen.status_code == 200
    texto_resumen = resumen.get_data(as_text=True)
    assert 'Total costos de cosecha' in texto_resumen
    assert 'Ganancia neta de cosecha' in texto_resumen
