import json
import os
import uuid


class CaseStore:
    """Cases saved in a local JSON file. Each case belongs to one lawyer."""

    def __init__(self, path):
        self.path = path
        self.cases = {}
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                try:
                    self.cases = json.load(f)
                except json.JSONDecodeError:
                    raise ValueError(f"{path} is broken, restore it from a backup")

    def save(self):
        temp = self.path + ".tmp"
        with open(temp, "w", encoding="utf-8") as f:
            json.dump(self.cases, f, ensure_ascii=False, indent=1)
            f.flush()
            os.fsync(f.fileno())
        os.replace(temp, self.path)  # so a crash never leaves half a file

    def create_case(self, lawyer_id, title):
        case_id = uuid.uuid4().hex[:8]
        while case_id in self.cases:
            case_id = uuid.uuid4().hex[:8]
        self.cases[case_id] = {"id": case_id, "owner": lawyer_id, "title": title, "documents": []}
        try:
            self.save()
        except OSError:
            del self.cases[case_id]
            raise
        return case_id

    def get_case(self, case_id, lawyer_id):
        if case_id not in self.cases:
            raise KeyError(f"no case with id {case_id}")
        case = self.cases[case_id]
        if case["owner"] != lawyer_id:
            raise PermissionError("this case belongs to another lawyer")
        return case

    def list_cases(self, lawyer_id):
        return [case for case in self.cases.values() if case["owner"] == lawyer_id]

    def add_document(self, case_id, lawyer_id, document):
        case = self.get_case(case_id, lawyer_id)
        case["documents"].append(document)
        try:
            self.save()
        except OSError:
            case["documents"].pop()  # not saved, so do not keep it in memory either
            raise
