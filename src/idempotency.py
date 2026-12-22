class EventDeduplicator:
    """
    Prevent successfully processed webhook events
    from being processed more than once.
    """

    def __init__(self):
        self.processed_event_ids = set()

    def is_duplicate(self, event_id):
        """
        Check whether an event has already been processed.
        """
        return event_id in self.processed_event_ids

    def mark_as_processed(self, event_id):
        """
        Register an event after successful delivery.
        """
        self.processed_event_ids.add(event_id)
