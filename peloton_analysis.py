from data.db import PelotonDB
from peloton.client import PelotonClient
from peloton.models import PerformanceData
from peloton.utils import classify_ride, require
import time
import matplotlib.pyplot as plt

class PelotonAnalysis:
    def __init__(self, client: PelotonClient, db: PelotonDB):          
        self.client = client
        self.db = db

    def sync(self):
        from_time = self.db.latest_workout_time()
        workout_summaries = sorted(self.client.get_workouts_from_time(from_time=from_time), key=lambda w: w.get('created_at', 0))
        #workout_summaries = self.client.get_workouts()
        for summary in workout_summaries:
            try:
                id = require(summary, 'id')
            except(KeyError, ValueError):
                continue
            if self.db.has_workout(id):
                continue

            # workout = self.client.get_workout(id)
            # if not workout:
            #     continue

            performance = self.client.get_workout_performance(id)
            if not performance:
                continue

            self.db.save_workout(summary)
            self.db.save_performance(id, performance)

    def analyze(self):
        workout_ids = self.db.get_workout_ids()

        for id in workout_ids:
            perf: PerformanceData = self.db.get_performance(id)
            workout_title = self.db.get_workout_title(id)
            if not perf or not perf.metrics:
                continue

            fig, ax = plt.subplots(figsize=(14, 6))

            for metric in perf.metrics:
                if not metric.values:
                    continue
                label = metric.display_name or metric.slug or "unknown"
                unit = f" ({metric.display_unit})" if metric.display_unit else ""
                ax.plot(metric.values, label=f"{label}{unit}", alpha=0.7)

            ax.set_xlabel("Time (s)")
            ax.set_ylabel("Value")
            ax.set_title(workout_title)
            ax.legend(loc="upper right", fontsize="small")
            plt.tight_layout()
            plt.show()