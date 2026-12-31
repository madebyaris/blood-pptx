#!/usr/bin/env bash
# Downloads Apache POI jars into bench/.cache/poi/ (gitignored) and compiles
# PoiBench. Idempotent. Requires curl + JDK 21.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
CACHE="$HERE/../../.cache/poi"
mkdir -p "$CACHE" "$HERE/classes"
MVN="https://repo1.maven.org/maven2"
JARS=(
  "org/apache/poi/poi/5.3.0/poi-5.3.0.jar"
  "org/apache/poi/poi-ooxml/5.3.0/poi-ooxml-5.3.0.jar"
  "org/apache/xmlbeans/xmlbeans/5.2.1/xmlbeans-5.2.1.jar"
  "org/apache/poi/poi-ooxml-lite/5.3.0/poi-ooxml-lite-5.3.0.jar"
  "org/apache/commons/commons-compress/1.26.2/commons-compress-1.26.2.jar"
  "org/apache/commons/commons-collections4/4.4/commons-collections4-4.4.jar"
  "org/apache/logging/log4j/log4j-api/2.21.1/log4j-api-2.21.1.jar"
  "org/apache/logging/log4j/log4j-core/2.21.1/log4j-core-2.21.1.jar"
  "com/github/virtuald/curvesapi/1.08/curvesapi-1.08.jar"
  "commons-io/commons-io/2.16.1/commons-io-2.16.1.jar"
  "com/zaxxer/SparseBitSet/1.3/SparseBitSet-1.3.jar"
  "org/apache/commons/commons-lang3/3.14.0/commons-lang3-3.14.0.jar"
)
for j in "${JARS[@]}"; do
  f="$CACHE/$(basename "$j")"
  if [ ! -f "$f" ]; then
    echo "fetch $j"
    curl -fsSL -o "$f" "$MVN/$j"
  fi
done
CP="$(ls "$CACHE"/*.jar | tr '\n' ':')"
javac -cp "$CP" -d "$HERE/classes" "$HERE/PoiBench.java"
echo "built PoiBench -> $HERE/classes"
