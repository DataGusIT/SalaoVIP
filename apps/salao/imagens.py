"""Validação e normalização de imagens enviadas por usuários."""

import io
import uuid

from django import forms
from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from PIL import Image, ImageOps, UnidentifiedImageError

TAMANHO_MAXIMO = 8 * 1024 * 1024
PIXELS_MAXIMOS = 50_000_000
FORMATOS = ("JPEG", "PNG", "WEBP")


def normalizar(arquivo, lado_maximo=1600):
    """Reencoda para WebP: remove EXIF (inclusive GPS), reduz e troca o nome."""
    if arquivo.size > TAMANHO_MAXIMO:
        raise ValidationError("A imagem passa de 8 MB. Envie uma versão menor.")
    try:
        arquivo.seek(0)
        with Image.open(arquivo, formats=FORMATOS) as img:
            if img.width * img.height > PIXELS_MAXIMOS:
                raise ValidationError("A resolução da imagem é grande demais.")
            img = ImageOps.exif_transpose(img).convert("RGB")
            img.thumbnail((lado_maximo, lado_maximo))
            saida = io.BytesIO()
            img.save(saida, "WEBP", quality=84)
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as erro:
        raise ValidationError("Não consegui ler o arquivo. Use uma foto JPG, PNG ou WebP.") from erro
    return ContentFile(saida.getvalue(), name=f"{uuid.uuid4().hex}.webp")


class ImagemSeguraField(forms.ImageField):
    def __init__(self, *args, lado_maximo=1600, **kwargs):
        self.lado_maximo = lado_maximo
        kwargs.setdefault("widget", forms.FileInput(attrs={"accept": "image/jpeg,image/png,image/webp"}))
        super().__init__(*args, **kwargs)

    def to_python(self, data):
        if data in self.empty_values:
            return None
        if getattr(data, "size", 0) > TAMANHO_MAXIMO:
            raise ValidationError("A imagem passa de 8 MB. Envie uma versão menor.")
        return normalizar(data, self.lado_maximo)
