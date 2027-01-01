import threading
import unittest
from concurrent.futures import ThreadPoolExecutor

from jarvis.communication import (
    CommunicationEvent,
    CommunicationMessage,
    EventDeliveryError,
    InMemoryEventDelivery,
    InMemoryMessageDelivery,
)


class InMemoryDeliveryConcurrencyTests(unittest.TestCase):
    def test_event_failure_does_not_skip_later_subscribers(self) -> None:
        delivery = InMemoryEventDelivery()
        received: list[CommunicationEvent] = []
        event = CommunicationEvent(source_id="agent-a", event_type="task.completed")

        def fail(_event: CommunicationEvent) -> None:
            raise RuntimeError("subscriber failed")

        delivery.subscribe("task.completed", fail)
        delivery.subscribe("task.completed", received.append)

        with self.assertRaises(EventDeliveryError) as raised:
            delivery.publish(event)

        self.assertEqual(raised.exception.event_type, "task.completed")
        self.assertEqual(len(raised.exception.failures), 1)
        self.assertEqual(received, [event])

    def test_event_publication_uses_a_stable_subscriber_snapshot(self) -> None:
        delivery = InMemoryEventDelivery()
        received: list[str] = []
        event = CommunicationEvent(source_id="agent-a", event_type="task.completed")

        def remove_next(_event: CommunicationEvent) -> None:
            delivery.unsubscribe("task.completed", second)

        def second(_event: CommunicationEvent) -> None:
            received.append("second")

        delivery.subscribe("task.completed", remove_next)
        delivery.subscribe("task.completed", second)

        delivery.publish(event)
        delivery.publish(event)

        self.assertEqual(received, ["second"])

    def test_concurrent_message_sends_deliver_each_call_once(self) -> None:
        delivery = InMemoryMessageDelivery()
        received: list[CommunicationMessage] = []
        delivery.register("agent-b", received.append)
        message = CommunicationMessage(sender_id="agent-a", recipient_id="agent-b")

        with ThreadPoolExecutor(max_workers=8) as executor:
            list(executor.map(lambda _index: delivery.send(message), range(100)))

        self.assertEqual(len(received), 100)
        self.assertTrue(all(item is message for item in received))

    def test_concurrent_event_publications_reach_subscriber(self) -> None:
        delivery = InMemoryEventDelivery()
        received: list[CommunicationEvent] = []
        delivery.subscribe("task.completed", received.append)
        events = [
            CommunicationEvent(
                source_id="agent-a",
                event_type="task.completed",
                event_id=f"event-{index}",
            )
            for index in range(100)
        ]

        with ThreadPoolExecutor(max_workers=8) as executor:
            list(executor.map(delivery.publish, events))

        self.assertEqual(len(received), 100)
        self.assertEqual({event.event_id for event in received}, {
            f"event-{index}" for index in range(100)
        })

    def test_concurrent_duplicate_message_registration_is_atomic(self) -> None:
        delivery = InMemoryMessageDelivery()
        barrier = threading.Barrier(2)

        def register() -> bool:
            barrier.wait()
            try:
                delivery.register("agent-b", lambda _message: None)
            except ValueError:
                return False
            return True

        with ThreadPoolExecutor(max_workers=2) as executor:
            results = list(executor.map(lambda _index: register(), range(2)))

        self.assertEqual(sum(results), 1)


if __name__ == "__main__":
    unittest.main()
