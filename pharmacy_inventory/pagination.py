"""Shared pagination for list pages. Pair with templates/_pagination.html."""
from django.core.paginator import Paginator
from django.db.models import QuerySet

DEFAULT_PER_PAGE = 10


def paginate(request, items, per_page=DEFAULT_PER_PAGE):
    """Split ``items`` into pages using ``?page=``.

    Returns a context dict with page_obj, page_range (elided) and
    filter_query (the current GET filters without ``page``) so page links keep
    the active search and filters. Bad page numbers fall back to the nearest
    valid page. Iterate ``page_obj`` in the template for the current rows.
    """
    if isinstance(items, QuerySet):
        # A unique tie-breaker so rows never repeat or vanish between pages.
        ordering = list(items.query.order_by or items.model._meta.ordering or [])
        if 'pk' not in ordering and '-pk' not in ordering:
            items = items.order_by(*ordering, 'pk')

    page_obj = Paginator(items, per_page).get_page(request.GET.get('page'))
    query = request.GET.copy()
    query.pop('page', None)
    return {
        'page_obj': page_obj,
        'page_range': page_obj.paginator.get_elided_page_range(
            page_obj.number, on_each_side=2, on_ends=1
        ),
        'filter_query': query.urlencode(),
    }
