"""İş kuralı ihlallerinde fırlatılan hatalar."""


class PerdeError(Exception):
    """Kullanıcıya gösterilebilen tüm alan hatalarının tabanı."""


class InvalidTransitionError(PerdeError):
    pass


class NotEnoughJurorsError(PerdeError):
    pass


class SchedulingError(PerdeError):
    pass


class ValidationError(PerdeError):
    pass


class NotAllowedError(PerdeError):
    pass


class NotFoundError(PerdeError):
    pass
