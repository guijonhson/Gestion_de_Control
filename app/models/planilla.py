from datetime import datetime

from app.config.database import db


class Planilla(db.Model):
    """Registro de pago de mano de obra de campo."""

    __tablename__ = 'planilla'

    id = db.Column(db.Integer, primary_key=True)
    id_finca = db.Column(db.Integer, db.ForeignKey('finca.id'), nullable=False)
    id_parcela = db.Column(db.Integer, db.ForeignKey('parcela.id'))
    id_aplicador = db.Column(db.Integer, db.ForeignKey('aplicador.id'))
    fecha = db.Column(db.Date, nullable=False, default=datetime.utcnow)
    fecha_fin = db.Column(db.Date)
    tipo_pago = db.Column(db.String(20), nullable=False, default='jornal')
    cantidad = db.Column(db.Float, nullable=False, default=0)
    tarifa = db.Column(db.Float, nullable=False, default=0)
    estado = db.Column(db.String(20), nullable=False, default='pendiente')
    # Gasto generado automáticamente al marcar la planilla como pagada.
    id_gasto = db.Column(db.Integer, db.ForeignKey('gasto.id'))
    observaciones = db.Column(db.Text)
    fecha_registro = db.Column(db.DateTime, default=datetime.utcnow)

    finca = db.relationship('Finca', back_populates='planillas')
    parcela = db.relationship('Parcela', back_populates='planillas')
    aplicador = db.relationship('Aplicador', back_populates='planillas')
    gasto = db.relationship('Gasto')

    @property
    def total(self):
        return float(self.cantidad or 0) * float(self.tarifa or 0)

    @property
    def periodo(self):
        if not self.fecha:
            return '-'
        inicio = self.fecha.strftime('%d/%m/%Y')
        if self.fecha_fin and self.fecha_fin != self.fecha:
            return f'{inicio} - {self.fecha_fin.strftime("%d/%m/%Y")}'
        return inicio
