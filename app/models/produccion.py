from app.config.database import db
from datetime import datetime

class Produccion(db.Model):
    __tablename__ = 'produccion'
    
    id = db.Column(db.Integer, primary_key=True)
    id_parcela = db.Column(db.Integer, db.ForeignKey('parcela.id'), nullable=False)
    id_cultivo = db.Column(db.Integer, db.ForeignKey('cultivo.id'), nullable=False)
    fecha_cosecha = db.Column(db.Date, nullable=False, default=datetime.utcnow)
    cantidad = db.Column(db.Float, nullable=False)
    unidad_medida = db.Column(db.String(20), default='kg')
    precio_venta = db.Column(db.Float, default=0)
    cantidad_trabajadores = db.Column(db.Integer, default=0)
    costo_mano_obra = db.Column(db.Float, default=0)
    otros_costos = db.Column(db.Float, default=0)
    observaciones = db.Column(db.Text)
    
    cultivo = db.relationship('Cultivo', back_populates='producciones')
    parcela = db.relationship('Parcela', back_populates='producciones')
    gastos = db.relationship('Gasto', back_populates='produccion', lazy=True)
    
    @property
    def ingreso_total(self):
        return float(self.cantidad or 0) * float(self.precio_venta or 0)
    
    @property
    def total_costos_cosecha(self):
        """Mano de obra de cosecha + otros costos (sacos, cajas, flete)."""
        return float(self.costo_mano_obra or 0) + float(self.otros_costos or 0)
    
    @property
    def ganancia_neta(self):
        return self.ingreso_total - self.total_costos_cosecha
