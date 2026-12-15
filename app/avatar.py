import base64
from io import BytesIO

from fastapi import HTTPException
from PIL import Image, ImageOps


def thumbnail(stream):
    try:
        with Image.open(stream, formats=['JPEG', 'PNG', 'WEBP']) as image:
            if image.width * image.height > 25_000_000:
                raise HTTPException(413, 'Escolha uma foto de até 25 megapixels.')
            image.thumbnail((1024, 1024))
            square = ImageOps.fit(ImageOps.exif_transpose(image).convert('RGBA'), (256, 256))
            clean = Image.new('RGB', square.size, 'white')
            clean.paste(square, mask=square.getchannel('A'))
            out = BytesIO()
            clean.save(out, 'JPEG', quality=88)
            return 'data:image/jpeg;base64,' + base64.b64encode(out.getvalue()).decode('ascii')
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as exc:
        raise HTTPException(422, 'Escolha uma foto válida em JPG, PNG ou WebP.') from exc
