from graphlib import CycleError, TopologicalSorter


def execution_order(steps):
    by_key = {s.key: s for s in steps}
    if len(by_key) != len(steps):
        raise ValueError("Step keys must be unique")
    graph = {}
    for s in steps:
        deps = set(s.requires)
        if len(deps) != len(s.requires) or not deps <= by_key.keys():
            raise ValueError("Dependencies must reference distinct steps in this pipeline")
        source = getattr(s.operation, "source", None)
        if source is not None:
            if source not in by_key:
                raise ValueError("Unknown input step")
            deps.add(source)
        graph[s.key] = sorted(deps)
    try:
        return list(TopologicalSorter(graph).static_order())
    except CycleError:
        raise ValueError("Pipeline contains a dependency cycle") from None
