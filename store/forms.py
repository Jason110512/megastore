from django import forms
from .models import Producto, Categoria, Orden


class ProductoForm(forms.ModelForm):
    class Meta:
        model = Producto
        fields = ['nombre', 'descripcion', 'precio', 'stock', 'categoria', 'imagen', 'estrellas', 'disponible']
        widgets = {
            'nombre': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Escribe el nombre......'}),
            'descripcion': forms.Textarea(attrs={'class': 'form-control', 'rows': 3, 'placeholder': 'Escribe una descripcion....'}),
            'precio': forms.NumberInput(attrs={'class': 'form-control', 'placeholder': '$0.00'}),
            'stock': forms.NumberInput(attrs={'class': 'form-control', 'placeholder': 'Cantidad de inventario...'}),
            'categoria': forms.Select(attrs={'class': 'form-select'}),
            'imagen': forms.FileInput(attrs={'class': 'form-control', 'accept': '.jpg,.png'}),
            'estrellas': forms.Select(attrs={'class': 'form-select'}),
            'disponible': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }


class EnvioForm(forms.ModelForm):
    # Campos extra para tarjeta (no se guardan en BD, solo se usan en frontend)
    numero_tarjeta = forms.CharField(
        required=False, max_length=19,
        widget=forms.TextInput(attrs={
            'class': 'form-control', 'placeholder': '1234 5678 9012 3456',
            'maxlength': '19', 'id': 'numero_tarjeta'
        })
    )
    nombre_tarjeta = forms.CharField(
        required=False, max_length=100,
        widget=forms.TextInput(attrs={
            'class': 'form-control', 'placeholder': 'Nombre en la tarjeta',
            'id': 'nombre_tarjeta'
        })
    )
    expiracion = forms.CharField(
        required=False, max_length=5,
        widget=forms.TextInput(attrs={
            'class': 'form-control', 'placeholder': 'MM/AA',
            'maxlength': '5', 'id': 'expiracion'
        })
    )
    cvv = forms.CharField(
        required=False, max_length=4,
        widget=forms.TextInput(attrs={
            'class': 'form-control', 'placeholder': '***',
            'maxlength': '4', 'type': 'password', 'id': 'cvv'
        })
    )
    # Campos para transferencia
    banco_origen = forms.CharField(
        required=False, max_length=100,
        widget=forms.TextInput(attrs={
            'class': 'form-control', 'placeholder': 'Nombre de tu banco',
            'id': 'banco_origen'
        })
    )
    referencia_transferencia = forms.CharField(
        required=False, max_length=50,
        widget=forms.TextInput(attrs={
            'class': 'form-control', 'placeholder': 'Número de referencia',
            'id': 'referencia_transferencia'
        })
    )

    class Meta:
        model = Orden
        fields = ['nombre_envio', 'direccion', 'ciudad', 'estado_envio', 'codigo_postal', 'metodo_pago']
        widgets = {
            'nombre_envio': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Nombre Completo'}),
            'direccion': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Dirección'}),
            'ciudad': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Ciudad'}),
            'estado_envio': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Estado'}),
            'codigo_postal': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Código Postal'}),
            'metodo_pago': forms.Select(
                choices=[
                    ('Tarjeta de Crédito', 'Tarjeta de Crédito'),
                    ('Transferencia', 'Transferencia'),
                    ('Efectivo', 'Efectivo'),
                ],
                attrs={'class': 'form-select', 'id': 'metodo_pago_select', 'onchange': 'togglePagoForm(this.value)'}
            ),
        }
        labels = {
            'nombre_envio': 'Nombre Completo',
            'direccion': 'Dirección',
            'ciudad': 'Ciudad',
            'estado_envio': 'Estado',
            'codigo_postal': 'Código Postal',
            'metodo_pago': 'Método de Pago',
        }
