from django.conf import settings


def app_info(request):
    """Expose the app version to every template as ``app_version``."""
    return {'app_version': settings.APP_VERSION}
