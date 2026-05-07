import qrcode
import io
from django.core.files.base import ContentFile
from events.models import Ticket


def generate_ticket(order):
    ticket = Ticket.objects.create(order=order)

    # QR encodes the unique ticket UUID
    qr = qrcode.QRCode(version=1, box_size=10, border=4)
    qr.add_data(str(ticket.id))
    qr.make(fit=True)

    img = qr.make_image(fill_color="black", back_color="white")
    buffer = io.BytesIO()
    img.save(buffer, format='PNG')
    buffer.seek(0)

    ticket.qr_code.save(f'{ticket.id}.png', ContentFile(buffer.read()), save=True)
    return ticket