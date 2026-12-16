class HarnessError(Exception):
    exit_code = 1


class ParseError(HarnessError):
    exit_code = 2


class ActionError(HarnessError):
    exit_code = 2


class TargetError(HarnessError):
    exit_code = 3


class ObserveError(HarnessError):
    exit_code = 3


class ConfigError(HarnessError):
    exit_code = 4


class ProviderError(HarnessError):
    exit_code = 4
