from datetime import datetime

from app.config.database import db


class Planificacion(db.Model):
    """Tarea programada de campo."""

    __tablename__ = 'planificacion'

    id = db.Column(db.Integer, primary_key=True)
    id_finca = db.Column(db.Integer, db.ForeignKey('finca.id'), nullable=False)
    id_parcela = db.Column(db.Integer, db.ForeignKey('parcela.id'))
    id_aplicador = db.Column(db.Integer, db.ForeignKey('aplicador.id'))
    fecha_programada = db.Column(db.Date, nullable=False, default=datetime.utcnow)
    tipo_actividad = db.Column(db.String(50), nullable=False)
    descripcion = db.Column(db.Text, nullable=False)
    estado = db.Column(db.String(20), nullable=False, default='pendiente')
    fecha_registro = db.Column(db.DateTime, default=datetime.utcnow)

    finca = db.relationship('Finca', back_populates='planificaciones')
    parcela = db.relationship('Parcela', back_populates='planificaciones')
    aplicador = db.relationship('Aplicador', back_populates='planificaciones')
