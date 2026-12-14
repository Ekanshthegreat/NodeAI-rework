# Mission-store baseline

`queue_baseline.py` measures serial PostgreSQL lifecycle transactions, not robot
motion or an HTTP API. Each cycle submits one mission, claims its robot, reports
running and reports success. No navigation command is sent.

Use a **new disposable database**, never an application database. The script
refuses nonempty mission tables and never deletes data. Migrate the database
first, install `services/mission_api/requirements.lock`, then run:

```sh
export NODEAI_DATABASE_URL='postgresql+psycopg://USER:PASSWORD@HOST/EMPTY_DATABASE'
cd services/mission_api
alembic upgrade head
NODEAI_BENCHMARK_DATABASE_URL="$NODEAI_DATABASE_URL" \
  python benchmarks/queue_baseline.py --warmup 20 --samples 200 > queue-result.json
```

Use a fresh database for each run; the tool leaves its rows intact. Keep the
client and database versions, CPU/memory limits and placement with the results.
[Initial result](results/initial-queue.json) used the existing local service image
and PostgreSQL 16 containers on one private Docker network; source was mounted
read-only. Both containers were discarded afterward.

Percentiles use nearest rank. Wall time excludes warmup but includes all client
work between measured cycles. CPU is the benchmark process only; peak RSS also
includes imports and warmup. PostgreSQL resource use, HTTP latency, concurrency,
queue saturation and physical effects are outside this measurement. Do not use
this number as fleet capacity or a production throughput claim.
