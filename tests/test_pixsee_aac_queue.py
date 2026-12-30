"""Test local AAC reader backpressure without any camera or remote transport."""
import io
import queue
import threading
import types
import unittest

from pixsee_media import AACEncoder


# A structurally valid seven-byte ADTS frame. No audio recording is used.
FRAME = bytes.fromhex("fff1508000fffc")


class ObservedQueue(queue.Queue):
    def __init__(self):
        super().__init__(maxsize=1)
        self.blocked = threading.Event()

    def put(self, item, *args, **kwargs):
        if self.full():
            self.blocked.set()
        return super().put(item, *args, **kwargs)


def reader_fixture():
    encoder = AACEncoder.__new__(AACEncoder)
    encoder.process = types.SimpleNamespace(stdout=io.BytesIO(FRAME))
    encoder.frames = ObservedQueue()
    encoder.frames.put(b"existing")
    encoder.finished = threading.Event()
    encoder.stop = threading.Event()
    encoder.error = None
    thread = threading.Thread(target=encoder._read, daemon=True)
    thread.start()
    return encoder, thread


class AACReaderQueueTests(unittest.TestCase):
    def test_cancel_during_full_queue_releases_reader_promptly(self):
        encoder, thread = reader_fixture()
        try:
            self.assertTrue(encoder.frames.blocked.wait(1))
            encoder.stop.set()
            self.assertTrue(encoder.finished.wait(1), "reader waited on an abandoned full queue")
            self.assertIsNone(encoder.error)
            self.assertEqual(encoder.frames.get_nowait(), b"existing")
        finally:
            encoder.stop.set()
            if encoder.frames.full():
                encoder.frames.get_nowait()
            thread.join(6)
        self.assertFalse(thread.is_alive())

    def test_active_consumer_draining_queue_preserves_frame(self):
        encoder, thread = reader_fixture()
        try:
            self.assertTrue(encoder.frames.blocked.wait(1))
            self.assertEqual(encoder.frames.get(timeout=1), b"existing")
            self.assertEqual(encoder.frames.get(timeout=1), FRAME)
            self.assertTrue(encoder.finished.wait(1))
            self.assertIsNone(encoder.error)
        finally:
            encoder.stop.set()
            thread.join(6)
        self.assertFalse(thread.is_alive())


if __name__ == "__main__":
    unittest.main()
