from datetime import datetime

from app.config.database import db


class RegistroGanadero(db.Model):
    """Evento de manejo pecuario (sanidad, compras y tratamientos)."""

    __tablename__ = 'registro_ganadero'

    id = db.Column(db.Integer, primary_key=True)
    id_finca = db.Column(db.Integer, db.ForeignKey('finca.id'), nullable=False)
    id_parcela = db.Column(
        db.Integer, db.ForeignKey('parcela.id', ondelete='SET NULL')
    )
    id_producto = db.Column(
        db.Integer, db.ForeignKey('producto.id', ondelete='SET NULL')
    )
    id_aplicador = db.Column(
        db.Integer, db.ForeignKey('aplicador.id', ondelete='SET NULL')
    )
    # Vínculos generados al registrar el costo (Inventario o Gastos).
    id_gasto = db.Column(
        db.Integer, db.ForeignKey('gasto.id', ondelete='SET NULL')
    )
    id_inventario = db.Column(
        db.Integer, db.ForeignKey('inventario.id', ondelete='SET NULL')
    )
    fecha = db.Column(db.Date, nullable=False, default=datetime.utcnow)
    tipo_evento = db.Column(db.String(50), nullable=False)
    producto_nombre = db.Column(db.String(100), nullable=False)
    grupo_animales = db.Column(db.String(100))
    cantidad = db.Column(db.Float, nullable=False, default=0)
    unidad_medida = db.Column(db.String(20), nullable=False, default='dosis')
    costo = db.Column(db.Float, default=0)
    # 'ninguno', 'gasto' o 'inventario'.
    destino_costo = db.Column(db.String(20), nullable=False, default='ninguno')
    responsable = db.Column(db.String(100), nullable=False)
    observaciones = db.Column(db.Text)
    fecha_registro = db.Column(db.DateTime, default=datetime.utcnow)

    finca = db.relationship('Finca', back_populates='registros_ganaderos')
    parcela = db.relationship('Parcela', back_populates='registros_ganaderos')
    producto = db.relationship('Producto', back_populates='registros_ganaderos')
    aplicador = db.relationship('Aplicador', back_populates='registros_ganaderos')
    gasto = db.relationship('Gasto')
    inventario = db.relationship('Inventario')

    @property
    def lote(self):
        if self.parcela:
            return self.parcela.numero_parcela
        return self.grupo_animales or '-'

    @property
    def destino_label(self):
        if not self.costo or self.costo <= 0:
            return 'Sin costo'
        if self.destino_costo == 'inventario' and self.id_inventario:
            return 'Inventario'
        if self.destino_costo == 'gasto' and self.id_gasto:
            return 'Gastos'
        return 'Sin aplicar'
