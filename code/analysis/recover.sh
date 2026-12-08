#!/bin/bash
# Study 4 recovery pass: harness v5 (two bug fixes), rerun runs lost to infrastructure errors, and run the runs that
# the per-site cap share skipped, with each block cap raised threefold for this pass only. Resumable: runs with a
# record are skipped. Log: ~/s4/recover.log
set -u
P=publications-516201; R=us-central1
IMG=$R-docker.pkg.dev/$P/cloud-run-source-deploy
SA=pub-runner@$P.iam.gserviceaccount.com
BB="--service-account projects/$P/serviceAccounts/$SA --gcs-source-staging-dir gs://$P-crawl/build/src --gcs-log-dir gs://$P-crawl/build/logs --region $R --quiet"
log() { echo "$(date -u +%FT%TZ) $*" | tee -a ~/s4/recover.log; }
cd ~/s4
# 1. base check: the two files being replaced must be the v4 sources
echo "00624eeb3bdfad1b08849613ffc57788dac56626df3b5fd55f38289eb6609e48  harness/s4_agent.py" | sha256sum -c - || { log "s4_agent.py is not the v4 source; stop"; exit 1; }
echo "c73d3c87a6725234e9d9477a038f68fad8c1e26f81615fbf03424b1a999ba817  harness/vendor_cu.py" | sha256sum -c - || { log "vendor_cu.py is not the v4 source; stop"; exit 1; }
cp ~/s4_agent_v5.py harness/s4_agent.py; cp ~/vendor_cu_v5.py harness/vendor_cu.py
log "harness v5 source hash $(cat harness/*.py harness/Dockerfile | sha256sum | cut -c1-64)"
gcloud builds submit harness --tag $IMG/s4-agent:v5 $BB > ~/s4/build_v5.log 2>&1 || { log "build failed"; exit 1; }
DIG=$(gcloud artifacts docker images describe $IMG/s4-agent:v5 --format='value(image_summary.digest)')
log "image s4-agent:v5 $DIG"
# 2. archive and remove error records
python3 ~/recover_prep.py | tee -a ~/s4/recover.log
# 3. recovery executions, one block at a time
for spec in "core 105" "probes 10" "factorial 7" "ablation 8" "repeats 6" "vendor 3" "frontier 31"; do
  set -- $spec; n=$1; cap=$(( $2 * 3 ))
  gcloud run jobs update s4-$n --region $R --image $IMG/s4-agent@$DIG --update-env-vars CAP_USD=$cap --quiet >/dev/null
  log "s4-$n recovery start, cap $cap"
  gcloud run jobs execute s4-$n --region $R --wait --quiet > /dev/null 2>&1
  ex=$(gcloud run jobs executions list --job s4-$n --region $R --limit 1 --format='value(name)')
  log "s4-$n recovery done: $ex $(gcloud run jobs executions describe $ex --region $R --format='value(status.succeededCount,status.failedCount)')"
done
log "RECOVERY_DONE"
