"""Validate adapter-produced API assets."""

from api_discovery.models import ApiAsset


class ApiAssetNormalizer:
    def normalize(self, assets: list[ApiAsset]) -> list[ApiAsset]:
        seen: set[str] = set()
        result: list[ApiAsset] = []
        for asset in assets:
            if asset.api_id in seen:
                raise ValueError(f"Duplicate api_id: {asset.api_id}")
            seen.add(asset.api_id)
            result.append(asset)
        return result
