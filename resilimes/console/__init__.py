"""HTTP / page composition root.

Production ``resilimes serve`` still enters through ``resilimes.api``.
Console may orchestrate one schedule or one evaluation run. It must not
compute a plan or judge constraints itself. Page rewiring onto
ScheduleOutput happens after rule construct and validate land.
"""
