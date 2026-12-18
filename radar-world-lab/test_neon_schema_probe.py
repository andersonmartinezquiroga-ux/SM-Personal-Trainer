from neon_schema_probe import inspect

class Cursor:
    def __init__(self, cols, constraints):
        self.cols=cols;self.constraints=constraints;self.n=0
    def __enter__(self): return self
    def __exit__(self,*args): return False
    def execute(self,sql,params):
        assert "%s" in sql and isinstance(params,tuple)
        self.n+=1
    def fetchall(self):
        if self.n==1: return [(c,) for c in self.cols]
        return [(self.constraints,)]
class DB:
    def __init__(self,cols,constraints): self.cols=cols;self.constraints=constraints
    def cursor(self): return Cursor(self.cols,self.constraints)

def test():
    from neon_schema_probe import REQUIRED_COLUMNS,REQUIRED_STATUSES
    statuses=" ".join(REQUIRED_STATUSES)
    current=inspect(DB(REQUIRED_COLUMNS,statuses))
    assert current["fencing_migration_needed"]
    assert not current["ready_for_existing_adapter"]
    migrated=inspect(DB(REQUIRED_COLUMNS|{"lease_token"},statuses))
    assert migrated["ready_for_existing_adapter"]
    assert not migrated["missing_columns"]
    assert not migrated["missing_statuses"]
    assert not inspect(DB(set(),statuses))["table_found"]
    return "schema probe: PASS"

if __name__=="__main__": print(test())
