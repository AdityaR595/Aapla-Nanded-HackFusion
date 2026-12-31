"""Compute an approval fingerprint for independent district review; does NOT approve a dataset."""
import hashlib,json,sys
from pathlib import Path
root=Path(sys.argv[1])
files=("department_directory.csv","grievance_category_master.csv","approved_grievance_history.csv")
hashes={name:hashlib.sha256((root/name).read_bytes()).hexdigest() for name in files}
print(json.dumps({"files":hashes,"fingerprint":hashlib.sha256(json.dumps(hashes,sort_keys=True).encode()).hexdigest()},indent=2))
