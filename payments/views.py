from django.shortcuts import render

from django.db import transaction
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import AllowAny
from events.models import Order, TicketTier
from .mpesa import MpesaService
from tickets.utils import generate_ticket


class InitiatePaymentView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        data = request.data
        tier_id = data.get('tier_id')
        quantity = int(data.get('quantity', 1))

        with transaction.atomic():
            tier = TicketTier.objects.select_for_update().get(id=tier_id)

            if tier.available < quantity:
                return Response({'error': 'Not enough tickets available'}, status=400)

            amount = tier.price * quantity
            order = Order.objects.create(
                tier=tier,
                quantity=quantity,
                attendee_name=data.get('name'),
                attendee_email=data.get('email'),
                phone_number=data.get('phone'),
                amount=amount,
                status='pending'
            )

            # Reserve the tickets
            tier.sold_quantity += quantity
            tier.save()

        mpesa = MpesaService()
        result = mpesa.stk_push(order.phone_number, amount, order.id)

        if result.get('ResponseCode') == '0':
            order.mpesa_checkout_id = result.get('CheckoutRequestID')
            order.save()
            return Response({'order_id': order.id, 'message': 'Check your phone for M-Pesa prompt'})

        # Payment initiation failed — release reservation
        with transaction.atomic():
            tier = TicketTier.objects.select_for_update().get(id=tier_id)
            tier.sold_quantity -= quantity
            tier.save()
        order.status = 'failed'
        order.save()
        return Response({'error': 'Payment initiation failed'}, status=400)


class MpesaCallbackView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        callback = request.data.get('Body', {}).get('stkCallback', {})
        checkout_id = callback.get('CheckoutRequestID')
        result_code = callback.get('ResultCode')

        try:
            order = Order.objects.get(mpesa_checkout_id=checkout_id)
        except Order.DoesNotExist:
            return Response({'status': 'ok'})

        if result_code == 0:
            # Payment successful
            items = callback.get('CallbackMetadata', {}).get('Item', [])
            receipt = next((i['Value'] for i in items if i['Name'] == 'MpesaReceiptNumber'), '')
            order.mpesa_receipt = receipt
            order.status = 'confirmed'
            order.save()
            # Generate QR tickets
            for _ in range(order.quantity):
                generate_ticket(order)
        else:
            # Payment failed — release reservation
            with transaction.atomic():
                tier = TicketTier.objects.select_for_update().get(id=order.tier.id)
                tier.sold_quantity -= order.quantity
                tier.save()
            order.status = 'failed'
            order.save()

        return Response({'status': 'ok'})


class OrderStatusView(APIView):
    permission_classes = [AllowAny]

    def get(self, request, order_id):
        order = Order.objects.get(id=order_id)
        tickets = []
        if order.status == 'confirmed':
            tickets = [{'id': str(t.id), 'qr_url': request.build_absolute_uri(t.qr_code.url)}
                       for t in order.tickets.all()]
        return Response({'status': order.status, 'tickets': tickets})
