"""Near-real-time refreshes must not drop a provisional detection every poll."""

import unittest
from datetime import datetime, timedelta, timezone

import rinex_downloader as rd


def _event(quake, detector_run, **extra):
    ev = {
        "usgs_id": "us-test",
        "quake_utc": quake.isoformat(),
        "status": "predicted",
        "detector_run": True,
        "detector_run_utc": detector_run.isoformat(),
        "rinex_downloaded": True,
        "rinex_dir": "rinex_live/us-test",
        "scored": False,
        "discord_alerted": True,
        "prediction": {"provisional": True, "detected": True, "reason": "ok"},
    }
    ev.update(extra)
    return ev


class ProvisionalRerunTests(unittest.TestCase):
    def setUp(self):
        self._cleared = []
        self._orig = rd._clear_running_log_score
        rd._clear_running_log_score = lambda usgs_id: self._cleared.append(usgs_id)

    def tearDown(self):
        rd._clear_running_log_score = self._orig

    def test_open_day_respects_two_hour_cadence(self):
        now = datetime.now(timezone.utc)
        ev = _event(now - timedelta(hours=1), now - timedelta(minutes=20))
        self.assertEqual(rd.queue_provisional_reruns([ev]), 0)
        self.assertTrue(ev["prediction"]["detected"])
        self.assertEqual(self._cleared, [])

    def test_first_pass_after_day_close_runs_immediately(self):
        now = datetime.now(timezone.utc)
        # Quake on a long-closed UTC day, but the detector ran minutes ago.
        ev = _event(datetime(2026, 11, 28, 3, 0, tzinfo=timezone.utc), now - timedelta(minutes=20))
        self.assertEqual(rd.queue_provisional_reruns([ev]), 1)
        self.assertIsNone(ev.get("prediction"))
        self.assertTrue(ev["nrt_final_done"])
        self.assertTrue(ev["nrt_restore"]["prediction"]["detected"])
        self.assertTrue(ev["discord_alerted"])
        self.assertIs(ev["nrt_prev_detected"], True)
        self.assertEqual(self._cleared, [])

    def test_later_passes_do_not_reset_every_poll(self):
        now = datetime.now(timezone.utc)
        ev = _event(
            datetime(2026, 11, 28, 3, 0, tzinfo=timezone.utc),
            now - timedelta(minutes=20),
            nrt_final_done=True,
        )
        self.assertEqual(rd.queue_provisional_reruns([ev]), 0)
        self.assertTrue(ev["prediction"]["detected"])
        self.assertEqual(ev["status"], "predicted")

    def test_closed_day_refreshes_again_after_cadence(self):
        now = datetime.now(timezone.utc)
        ev = _event(
            datetime(2026, 11, 28, 3, 0, tzinfo=timezone.utc),
            now - timedelta(hours=rd.NRT_RERUN_H + 0.1),
            nrt_final_done=True,
        )
        self.assertEqual(rd.queue_provisional_reruns([ev]), 1)
        self.assertIsNone(ev.get("prediction"))

    def test_zero_file_download_restores_prediction_and_skips_retry_counter(self):
        ev = _event(datetime(2026, 11, 28, 3, 0, tzinfo=timezone.utc), datetime.now(timezone.utc))
        rd.queue_provisional_reruns([ev])
        self.assertEqual(rd.finish_nrt_download(ev, 0, None), "restored")
        self.assertTrue(ev["prediction"]["detected"])
        self.assertEqual(ev["status"], "predicted")
        self.assertTrue(ev["rinex_downloaded"])
        self.assertTrue(ev["detector_run"])
        self.assertNotIn("rinex_retries", ev)
        self.assertNotIn("nrt_restore", ev)
        self.assertEqual(self._cleared, [])

    def test_successful_download_clears_score_only_after_files_exist(self):
        ev = _event(datetime(2026, 11, 28, 3, 0, tzinfo=timezone.utc), datetime.now(timezone.utc))
        rd.queue_provisional_reruns([ev])
        self.assertEqual(self._cleared, [])
        self.assertEqual(rd.finish_nrt_download(ev, 3, "rinex_live/us-test"), "ready")
        self.assertEqual(ev["status"], "rinex_ready")
        self.assertTrue(ev["rinex_downloaded"])
        self.assertNotIn("nrt_restore", ev)
        self.assertEqual(self._cleared, ["us-test"])

    def test_interrupted_reset_is_restored(self):
        ev = {
            "usgs_id": "us-test",
            "status": "queued",
            "prediction": None,
            "nrt_restore": {
                "prediction": {"provisional": True, "detected": True},
                "status": "predicted",
                "scored": False,
                "discord_alerted": True,
                "rinex_downloaded": True,
                "detector_run": True,
                "detector_run_utc": "2026-12-01T00:00:00+00:00",
            },
        }
        self.assertEqual(rd.restore_unfinished_nrt([ev]), 1)
        self.assertTrue(ev["prediction"]["detected"])
        self.assertEqual(ev["status"], "predicted")
        self.assertNotIn("nrt_restore", ev)

    def test_plain_download_failure_still_counts_retries(self):
        ev = {"usgs_id": "us-plain", "status": "queued", "rinex_retries": 1}
        self.assertEqual(rd.finish_nrt_download(ev, 0, None), "failed")
        self.assertEqual(ev["status"], "rinex_failed")
        self.assertEqual(ev["rinex_retries"], 2)


if __name__ == "__main__":
    unittest.main()
