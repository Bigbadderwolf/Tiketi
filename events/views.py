from django.shortcuts import render
from .models import Event

def home(request):
    """Home page view"""
    return render(request, 'events/home.html')

def event_list(request):
    """List all events"""
    events = Event.objects.filter(is_published=True)
    return render(request, 'events/event_list.html', {'events': events})
