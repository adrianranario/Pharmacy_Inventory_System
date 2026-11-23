from .permissions import can_administrate


def access(request):
    return {'can_administrate': can_administrate(request.user)}
