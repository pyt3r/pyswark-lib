from pydantic import Field
from pyswark.workflow.executable.cache_catalog import (
    CacheCatalogInterface,
    cache_entry_name,
    names_matching_group,
    signature_matches_model,
)


class DictCacheCatalog(CacheCatalogInterface):
    backend: dict = Field(default_factory=dict, exclude=True, repr=False)

    def __contains__(self, signature):
        return signature in self.backend

    def extract(self, signature, executor):
        return self.backend[signature]

    def postWithThreadPoolExecutor(self, payload, executor, *, output_slot_uris=None):
        futures = []
        for signature, outputs in payload.items():
            futures.append(executor.submit(self._post, signature, outputs))
        return futures

    def _post(self, signature, outputs):
        self.backend[signature] = outputs

    def purgeIndividual(self, name) -> int:
        if name not in self.backend:
            return 0
        del self.backend[name]
        return 1

    def purgeGroup(self, group=None) -> int:
        keys = list(self.backend)
        hub_names = {cache_entry_name(k): k for k in keys if isinstance(k, tuple)}
        if group is None:
            matched = keys
        else:
            matched = [
                hub_names[n]
                for n in names_matching_group(hub_names.keys(), group)
                if n in hub_names
            ]
        for key in matched:
            del self.backend[key]
        return len(matched)

    def purgeForModel(self, model) -> int:
        keys = [k for k in self.backend if signature_matches_model(k, model)]
        for key in keys:
            del self.backend[key]
        return len(keys)

    def purgeSignature(self, signature) -> bool:
        if signature not in self.backend:
            return False
        del self.backend[signature]
        return True
