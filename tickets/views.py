from django.shortcuts import render

from django.utils import timezone
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from events.models import Ticket


class CheckInView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        ticket_id = request.data.get('ticket_id')
        try:
            ticket = Ticket.objects.select_related('order__tier__event').get(id=ticket_id)
        except Ticket.DoesNotExist:
            return Response({'valid': False, 'error': 'Ticket not found'}, status=404)

        if ticket.is_used:
            return Response({'valid': False, 'error': 'Ticket already used', 'used_at': ticket.used_at})

        if ticket.order.status != 'confirmed':
            return Response({'valid': False, 'error': 'Payment not confirmed'})

        ticket.is_used = True
        ticket.used_at = timezone.now()
        ticket.save()

        return Response({
            'valid': True,
            'attendee': ticket.order.attendee_name,
            'event': ticket.order.tier.event.title,
            'tier': ticket.order.tier.name,
        })

# Create your views here.
