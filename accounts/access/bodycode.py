from accounts.models import Site, SiteLinks, Role
 
 
def operator_site(operator, site_id):
    """
    Returns the site object if the operator is allowed to see it, otherwise returns None.
    """
    # 1. Is the operator allowed to see this site?
    if operator.is_platform_admin:
        site = Site.objects.filter(
            id=site_id, organisation=operator.organisation, is_active=True
        ).first()
    else:
        works_here = SiteLinks.objects.filter(
            user=operator,
            site_id=site_id,
            is_active=True,
            roles__in=[Role.SUPERVISORS, Role.SITEADMIN],
        ).exists()
        site = Site.objects.filter(id=site_id, is_active=True).first() if works_here else None

    return site


def managed_sites(user):
    """
    Every active site this person runs: all of them for a platform admin,
    otherwise the ones where they're a supervisor or site admin.
    """
    sites = Site.objects.filter(organisation=user.organisation, is_active=True)
    if user.is_platform_admin:
        return sites
    site_ids = SiteLinks.objects.filter(
        user=user, is_active=True, roles__in=[Role.SUPERVISORS, Role.SITEADMIN]
    ).values_list("site_id", flat=True)
    return sites.filter(id__in=site_ids)
