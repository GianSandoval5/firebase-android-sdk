#!/usr/bin/env python3
import json
import os
import shutil
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path.cwd()
OUT = ROOT / 'verification-results'
OUT.mkdir(exist_ok=True)
BASE = 'ad67860cf6a97c3df1423efa65c270eec023fbf4'
MODULE = 'transport/transport-runtime'
TASK = 'transport:transport-runtime'
SOURCE = ROOT / MODULE / 'src/main/java/com/google/android/datatransport/runtime/scheduling/jobscheduling/JobInfoSchedulerService.java'
TEST = ROOT / MODULE / 'src/test/java/com/google/android/datatransport/runtime/JobInfoSchedulerServiceTest.java'
TEST_CLASS = 'com.google.android.datatransport.runtime.JobInfoSchedulerServiceTest'
results = {'base': BASE, 'commands': []}


def run(name, args, timeout=1800):
    process = subprocess.run(args, cwd=ROOT, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, text=True, timeout=timeout)
    (OUT / (name + '.log')).write_text(process.stdout)
    results['commands'].append({'name': name, 'args': args, 'exit': process.returncode})
    (OUT / 'results.json').write_text(json.dumps(results, indent=2))
    print(name, 'exit', process.returncode, flush=True)
    if process.returncode:
        print(process.stdout[-15000:], flush=True)
    return process


def gradle(name, tasks):
    return run(name, ['./gradlew', '--no-daemon', '--max-workers=2', '--console=plain'] + tasks)


def preserve_xml(name):
    destination = OUT / name
    destination.mkdir(exist_ok=True)
    for p in (ROOT / MODULE / 'build/test-results').rglob('*.xml'):
        target = destination / p.relative_to(ROOT / MODULE / 'build/test-results')
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(p, target)


assert run('java', ['java', '-version']).returncode == 0
assert gradle('format-write', [':' + TASK + ':spotlessApply']).returncode == 0
for path in [SOURCE, TEST, ROOT / MODULE / 'CHANGELOG.md']:
    (OUT / (path.name + '.txt')).write_bytes(path.read_bytes())
patched = SOURCE.read_bytes()
try:
    SOURCE.write_bytes(subprocess.check_output(['git', 'show', BASE + ':' + str(SOURCE.relative_to(ROOT))]))
    p = gradle('baseline-regressions', [':' + TASK + ':testDebugUnitTest', '--tests', TEST_CLASS])
    preserve_xml('baseline-xml')
    suites = list((OUT / 'baseline-xml').rglob('TEST-' + TEST_CLASS + '.xml'))
    assert suites, 'No upstream Robolectric JUnit XML produced'
    suite = ET.parse(suites[0]).getroot()
    failed = [t.attrib['name'] for t in suite.findall('testcase') if t.find('failure') is not None or t.find('error') is not None]
    assert p.returncode != 0 and set(failed) == {'onStartJob_pendingCompletionDoesNotCaptureServiceStrongly', 'onStartJob_completionAfterServiceCollectionDoesNotFinishJob'}, failed
    results['baseline_failures'] = failed
finally:
    SOURCE.write_bytes(patched)

failed = []
for name, tasks in [
    ('patched-module-check', [':' + TASK + ':check', 'withErrorProne']),
    ('format-check', [':' + TASK + ':spotlessCheck']),
]:
    if gradle(name, tasks).returncode:
        failed.append(name)
preserve_xml('patched-xml')
results['failed_checks'] = failed
results['complete'] = not failed
(OUT / 'results.json').write_text(json.dumps(results, indent=2))
assert not failed, failed
