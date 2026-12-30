"""Held notifications retain lane/request ownership until they are spoken or retired."""
import unittest
from unittest.mock import Mock

from kasa_sr.speech.speech_engine import SpeechEngine, SpeechPriority as P, UtteranceStatus as S


class HeldNoticeOwnership(unittest.TestCase):
    def engine(self):
        e = SpeechEngine()
        e.worker = Mock()
        e.worker.is_healthy.return_value = True
        e._schedule_release = Mock()
        return e

    def hold(self, e, text, app, conversation=''):
        e.mark_input_activity()
        return e.speak(text, P.DIRECT_REQUEST, app_name=app, notice_source='whatsapp', conversation=conversation)

    def release(self, e):
        e._last_activity = e._last_typing = e._last_user_speech = 0
        e._release_held()

    def summary(self, e):
        a = self.hold(e, 'Kept message one', 'kept', 'A')
        b = self.hold(e, 'Kept message two', 'other', 'B')
        c = self.hold(e, 'Old page message', 'old', 'C')
        self.release(e)
        return a, b, c

    def test_leaving_source_retires_held_notice_without_removing_other_source(self):
        e = self.engine()
        old = self.hold(e, 'Old page', 'old')
        kept = self.hold(e, 'Other message', 'other')
        self.assertEqual(e.drop_from('old'), 1)
        self.assertEqual(old.status, S.HELD_FOR_REVIEW)
        self.assertEqual(e._typing_held, [kept])
        self.release(e)
        self.assertIs(e.current_utterance, kept)
        e._on_backend_idle()
        self.assertIsNone(e.current_utterance)

    def test_identical_text_only_deduplicates_in_same_lane_and_conversation(self):
        e = self.engine()
        a = self.hold(e, 'Hello', 'chat', 'Alice')
        b = self.hold(e, 'Hello', 'chat', 'Bob')
        c = self.hold(e, 'Hello', 'other', 'Alice')
        duplicate = self.hold(e, 'Hello', 'chat', 'Alice')
        self.assertEqual(e._typing_held, [a, b, c])
        self.assertEqual(duplicate.status, S.INTERRUPTED)

    def test_wait_and_cancel_held_request_by_identity(self):
        e = self.engine()
        old = self.hold(e, 'One', 'chat')
        kept = self.hold(e, 'Two', 'chat')
        self.assertIsNone(e.wait_for_utterance(old, timeout=0))
        e.cancel_utterance(old)
        self.assertEqual(old.status, S.INTERRUPTED)
        self.assertIs(e.wait_for_utterance(old, timeout=0), False)
        self.assertEqual(e._typing_held, [kept])

    def test_held_overflow_marks_evicted_record_reviewable(self):
        e = self.engine()
        records = [self.hold(e, f'Notice {i}', 'chat') for i in range(21)]
        self.assertEqual(e._typing_held, records[1:])
        self.assertEqual(records[0].status, S.HELD_FOR_REVIEW)
        self.assertIs(e.wait_for_utterance(records[0], timeout=0), False)
        self.assertIsNone(e.wait_for_utterance(records[-1], timeout=0))

    def test_queued_summary_drops_only_invalidated_member(self):
        e = self.engine()
        current = e.speak('User reading', P.DIRECT_REQUEST)
        self.summary(e)
        self.assertIs(e.current_utterance, current)
        summary, = e.deferred_queue
        self.assertIn('Old page message', summary.original_text)
        self.assertEqual(e.drop_from('old'), 1)
        self.assertIs(e.current_utterance, current)
        updated, = e.deferred_queue
        self.assertNotIn('Old page message', updated.original_text)
        self.assertIn('Kept message two', updated.original_text)
        self.assertIn('Two', updated.original_text)
        e._on_backend_idle()
        self.assertIs(e.current_utterance, updated)

    def test_reheld_summary_is_updated_before_next_pause(self):
        e = self.engine()
        self.summary(e)
        summary = e.current_utterance
        e.stop_for_typing()
        self.assertIn(summary, e._typing_held)
        self.assertEqual(e.drop_from('old'), 1)
        self.release(e)
        self.assertNotIn('Old page message', e.current_utterance.original_text)
        self.assertIn('Kept message two', e.current_utterance.original_text)

    def test_current_summary_is_interrupted_and_surviving_members_released(self):
        e = self.engine()
        self.summary(e)
        summary = e.current_utterance
        self.assertEqual(e.drop_from('old'), 1)
        self.assertEqual(summary.status, S.INTERRUPTED)
        self.assertIsNot(e.current_utterance, summary)
        self.assertNotIn('Old page message', e.current_utterance.original_text)
        self.assertIn('Kept message two', e.current_utterance.original_text)
        e.worker.cancel.assert_called_once()

    def test_summary_of_reheld_summary_preserves_original_ownership(self):
        e = self.engine()
        self.summary(e)
        e.stop_for_typing()
        self.hold(e, 'Fourth', 'fourth')
        self.hold(e, 'Fifth', 'fifth')
        self.release(e)
        self.assertIn('Five', e.current_utterance.original_text)
        self.assertEqual(e.drop_from('old'), 1)
        self.assertIn('Four', e.current_utterance.original_text)

    def test_nested_summaries_keep_the_existing_twenty_notice_bound(self):
        e = self.engine()
        for i in range(20):
            self.hold(e, f'First {i}', 'old')
        self.release(e)
        e.stop_for_typing()
        for i in range(19):
            self.hold(e, f'Second {i}', 'new')
        self.release(e)
        self.assertEqual(len(e.current_utterance.summary_members), 20)
        self.assertEqual(e.current_utterance.summary_members[-1].original_text, 'Second 18')
        self.assertEqual(e.current_utterance.summary_members[0].original_text, 'First 19')

    def test_summary_with_no_remaining_members_never_plays(self):
        e = self.engine()
        current = e.speak('User reading', P.DIRECT_REQUEST)
        for i in range(3):
            self.hold(e, f'Old {i}', 'old')
        self.release(e)
        self.assertEqual(e.drop_from('old'), 3)
        self.assertIs(e.current_utterance, current)
        self.assertFalse(e.deferred_queue)
        e._on_backend_idle()
        self.assertIsNone(e.current_utterance)


if __name__ == '__main__':
    unittest.main()
