from django.core.files.storage import default_storage
from django.http import FileResponse, Http404
from django.views.decorators.http import require_safe
from PIL import Image


@require_safe
def uploaded_image(request, name):
    try:
        image = default_storage.open(name)
    except FileNotFoundError as error:
        raise Http404("Foto tidak ditemukan.") from error

    try:
        with Image.open(image) as decoded:
            content_type = Image.MIME.get(decoded.format)
        if not content_type or not content_type.startswith("image/"):
            raise ValueError("Format foto tidak didukung.")
        image.seek(0)
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as error:
        image.close()
        raise Http404("Foto tidak dapat dibaca.") from error

    response = FileResponse(image, content_type=content_type)
    response["X-Content-Type-Options"] = "nosniff"
    return response
