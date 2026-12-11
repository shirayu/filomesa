#!/bin/sh

set -eu

mkdir -p /etc/seaweedfs
access_key=$(cat /run/filomesa/secrets/storage-access-key-id)
secret_key=$(cat /run/filomesa/secrets/storage-secret-access-key)
printf '{"identities":[{"name":"admin","credentials":[{"accessKey":"%s","secretKey":"%s"}],"actions":["Admin","Read","Write","List","Tagging"]}]}' \
  "$access_key" "$secret_key" >/etc/seaweedfs/s3.json
exec weed s3 -ip.bind=0.0.0.0 -port=8333 -filer=seaweedfs-filer:8888 -config=/etc/seaweedfs/s3.json
