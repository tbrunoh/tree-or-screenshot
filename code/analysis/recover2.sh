#!/bin/bash
# Study 4 recovery round 2: harness v6 (two more bug fixes), rerun only the runs lost to those bugs. Log: ~/s4/recover.log
set -u
P=publications-516201; R=us-central1
IMG=$R-docker.pkg.dev/$P/cloud-run-source-deploy
SA=pub-runner@$P.iam.gserviceaccount.com
BB="--service-account projects/$P/serviceAccounts/$SA --gcs-source-staging-dir gs://$P-crawl/build/src --gcs-log-dir gs://$P-crawl/build/logs --region $R --quiet"
log() { echo "$(date -u +%FT%TZ) $*" | tee -a ~/s4/recover.log; }
cd ~/s4
echo "9eed0e6082eca66b5b5d438b3a070eedd06fa566e4285fece894a1d241c19670  -" > /tmp/v5h
cat harness/*.py harness/Dockerfile | sha256sum | diff -q - /tmp/v5h >/dev/null || { log "harness is not the v5 source; stop"; exit 1; }
python3 ~/v6patch.py | tee -a ~/s4/recover.log || { log "patch failed"; exit 1; }
log "harness v6 source hash $(cat harness/*.py harness/Dockerfile | sha256sum | cut -c1-64)"
gcloud builds submit harness --tag $IMG/s4-agent:v6 $BB > ~/s4/build_v6.log 2>&1 || { log "v6 build failed"; exit 1; }
DIG=$(gcloud artifacts docker images describe $IMG/s4-agent:v6 --format='value(image_summary.digest)')
log "image s4-agent:v6 $DIG"
python3 ~/recover_prep2.py | tee -a ~/s4/recover.log
for spec in "core 105" "vendor 3"; do
  set -- $spec; n=$1; cap=$(( $2 * 3 ))
  gcloud run jobs update s4-$n --region $R --image $IMG/s4-agent@$DIG --update-env-vars CAP_USD=$cap --quiet >/dev/null
  log "s4-$n round 2 start, cap $cap"
  gcloud run jobs execute s4-$n --region $R --wait --quiet > /dev/null 2>&1
  ex=$(gcloud run jobs executions list --job s4-$n --region $R --limit 1 --format='value(name)')
  log "s4-$n round 2 done: $ex $(gcloud run jobs executions describe $ex --region $R --format='value(status.succeededCount,status.failedCount)')"
done
log "ROUND2_DONE"
python3 -u ~/fetch4.py > ~/s4/an3.log 2>&1 && python3 -u ~/analyze4b.py >> ~/s4/an3.log 2>&1 && python3 ~/extra4.py >> ~/s4/an3.log 2>&1 && python3 ~/diag6.py >> ~/s4/an3.log 2>&1 && cp ~/s4/results4.json ~/s4/muse/r3.json
log "ANALYSIS3_DONE"
