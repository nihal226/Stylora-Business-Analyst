"""Safe public errors for analytics operations."""


class AnalyticsError(RuntimeError):
    error_code = "analytics_error"

    def __str__(self) -> str:
        return self.error_code


class InvalidAnalyticsFilter(AnalyticsError):
    error_code = "invalid_analytics_filter"


class AnalyticsBranchNotFound(AnalyticsError):
    error_code = "analytics_branch_not_found"


class AnalyticsBranchInactive(AnalyticsError):
    error_code = "analytics_branch_inactive"


class AnalyticsSnapshotUnavailable(AnalyticsError):
    error_code = "analytics_snapshot_unavailable"


class AnalyticsQueryFailed(AnalyticsError):
    error_code = "analytics_query_failed"


class AnalyticsConfigurationInvalid(AnalyticsError):
    error_code = "analytics_configuration_invalid"
