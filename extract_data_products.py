#!/usr/bin/env python3
"""
Atlan Data Products Extraction Script

This script connects to an Atlan tenant and extracts all data products
along with their associated assets and metadata, outputting to a CSV file.

Usage:
    1. Update the ATLAN_BASE_URL and ATLAN_API_TOKEN constants below
    2. Run: pip install pyatlan
    3. Run: python extract_data_products.py
"""

import csv
import json
import logging
from datetime import datetime
from typing import Any, Optional

from pyatlan.client.atlan import AtlanClient
from pyatlan.model.assets import Asset, DataProduct
from pyatlan.model.fluent_search import FluentSearch, CompoundQuery
from pyatlan.model.enums import AtlanConnectorType

# =============================================================================
# CONFIGURATION - Update these values with your Atlan tenant credentials
# =============================================================================
ATLAN_BASE_URL = "https://your-tenant.atlan.com"  # Replace with your Atlan URL
ATLAN_API_TOKEN = "your-api-token-here"  # Replace with your API token

# Output file configuration
OUTPUT_CSV_FILE = f"data_products_export_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"

# =============================================================================
# Logging setup
# =============================================================================
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def get_atlan_client() -> AtlanClient:
    """
    Initialize and return an Atlan client with the configured credentials.
    """
    logger.info(f"Connecting to Atlan at {ATLAN_BASE_URL}")
    client = AtlanClient(base_url=ATLAN_BASE_URL, api_key=ATLAN_API_TOKEN)
    logger.info("Successfully connected to Atlan")
    return client


def extract_atlan_tags(asset: Asset) -> str:
    """Extract Atlan tags from an asset as a comma-separated string."""
    if not asset.atlan_tags:
        return ""
    try:
        tag_names = [tag.type_name for tag in asset.atlan_tags if tag.type_name]
        return ", ".join(tag_names)
    except Exception as e:
        logger.warning(f"Error extracting tags: {e}")
        return ""


def extract_assigned_terms(asset: Asset) -> str:
    """Extract assigned glossary terms from an asset as a comma-separated string."""
    if not asset.assigned_terms:
        return ""
    try:
        term_names = []
        for term in asset.assigned_terms:
            if hasattr(term, 'name') and term.name:
                term_names.append(term.name)
            elif hasattr(term, 'display_name') and term.display_name:
                term_names.append(term.display_name)
            elif hasattr(term, 'qualified_name') and term.qualified_name:
                term_names.append(term.qualified_name)
        return ", ".join(term_names)
    except Exception as e:
        logger.warning(f"Error extracting terms: {e}")
        return ""


def extract_owners(asset: Asset) -> str:
    """Extract owner users and groups as a comma-separated string."""
    owners = []
    if asset.owner_users:
        owners.extend([f"user:{u}" for u in asset.owner_users])
    if asset.owner_groups:
        owners.extend([f"group:{g}" for g in asset.owner_groups])
    return ", ".join(owners)


def extract_custom_metadata(asset: Asset, client: AtlanClient) -> str:
    """
    Extract custom metadata from an asset.
    Returns a JSON string of all custom metadata sets and their values.
    """
    try:
        if hasattr(asset, 'custom_metadata_sets') and asset.custom_metadata_sets:
            return json.dumps(asset.custom_metadata_sets, default=str)

        # Try to get business attributes if available
        if hasattr(asset, 'business_attributes') and asset.business_attributes:
            return json.dumps(asset.business_attributes, default=str)
    except Exception as e:
        logger.warning(f"Error extracting custom metadata: {e}")
    return ""


def format_asset_metadata(asset: Asset, client: AtlanClient) -> dict:
    """
    Extract all relevant metadata from an asset into a dictionary.
    """
    return {
        "guid": asset.guid or "",
        "qualified_name": asset.qualified_name or "",
        "name": asset.name or "",
        "display_name": getattr(asset, 'display_name', '') or "",
        "type_name": asset.type_name or "",
        "description": asset.description or getattr(asset, 'user_description', '') or "",
        "certificate_status": getattr(asset, 'certificate_status', '') or "",
        "certificate_status_message": getattr(asset, 'certificate_status_message', '') or "",
        "atlan_tags": extract_atlan_tags(asset),
        "assigned_terms": extract_assigned_terms(asset),
        "owners": extract_owners(asset),
        "custom_metadata": extract_custom_metadata(asset, client),
        "created_by": asset.created_by or "",
        "updated_by": asset.updated_by or "",
        "create_time": str(asset.create_time) if asset.create_time else "",
        "update_time": str(asset.update_time) if asset.update_time else "",
        "connector_name": getattr(asset, 'connector_name', '') or "",
        "connection_qualified_name": getattr(asset, 'connection_qualified_name', '') or "",
    }


def format_data_product_metadata(dp: DataProduct, client: AtlanClient) -> dict:
    """
    Extract all relevant metadata from a DataProduct into a dictionary.
    Includes data product specific fields.
    """
    base_metadata = format_asset_metadata(dp, client)

    # Add data product specific fields
    data_product_specific = {
        "data_domain": getattr(dp, 'data_domain', None),
        "data_product_status": getattr(dp, 'data_product_status', '') or "",
        "data_product_criticality": getattr(dp, 'data_product_criticality', '') or "",
        "data_product_sensitivity": getattr(dp, 'data_product_sensitivity', '') or "",
        "data_product_visibility": getattr(dp, 'data_product_visibility', '') or "",
        "data_product_score": getattr(dp, 'data_product_score', '') or "",
        "data_product_score_updated_at": str(getattr(dp, 'data_product_score_updated_at', '')) or "",
        "data_product_assets_dsl": getattr(dp, 'data_product_assets_d_s_l', '') or "",
        "data_product_assets_playbook_filter": getattr(dp, 'data_product_assets_playbook_filter', '') or "",
    }

    # Handle data domain name extraction
    if data_product_specific["data_domain"]:
        try:
            domain = data_product_specific["data_domain"]
            if hasattr(domain, 'name'):
                data_product_specific["data_domain_name"] = domain.name
            elif hasattr(domain, 'display_name'):
                data_product_specific["data_domain_name"] = domain.display_name
            else:
                data_product_specific["data_domain_name"] = str(domain)
        except:
            data_product_specific["data_domain_name"] = ""
    else:
        data_product_specific["data_domain_name"] = ""

    base_metadata.update(data_product_specific)
    return base_metadata


def get_all_data_products(client: AtlanClient) -> list[DataProduct]:
    """
    Retrieve all data products from the Atlan tenant with their metadata.
    """
    logger.info("Searching for all data products...")

    # Build FluentSearch to get all DataProducts with related metadata
    search = (
        FluentSearch()
        .where(CompoundQuery.asset_type(DataProduct))
        .where(CompoundQuery.active_assets())
        .include_on_results(DataProduct.ATLAN_TAGS)
        .include_on_results(DataProduct.ASSIGNED_TERMS)
        .include_on_results(DataProduct.OWNER_USERS)
        .include_on_results(DataProduct.OWNER_GROUPS)
        .include_on_results(DataProduct.DESCRIPTION)
        .include_on_results(DataProduct.USER_DESCRIPTION)
        .include_on_results(DataProduct.CERTIFICATE_STATUS)
        .include_on_results(DataProduct.CERTIFICATE_STATUS_MESSAGE)
        .include_on_results(DataProduct.CREATE_TIME)
        .include_on_results(DataProduct.UPDATE_TIME)
        .include_on_results(DataProduct.CREATED_BY)
        .include_on_results(DataProduct.UPDATED_BY)
        .page_size(100)
    )

    # Add data product specific attributes if they exist
    try:
        search = search.include_on_results(DataProduct.DATA_DOMAIN)
    except AttributeError:
        logger.warning("DATA_DOMAIN attribute not available")

    try:
        search = search.include_on_results(DataProduct.DATA_PRODUCT_ASSETS_D_S_L)
    except AttributeError:
        logger.warning("DATA_PRODUCT_ASSETS_D_S_L attribute not available")

    try:
        search = search.include_on_results(DataProduct.DATA_PRODUCT_ASSETS_PLAYBOOK_FILTER)
    except AttributeError:
        logger.warning("DATA_PRODUCT_ASSETS_PLAYBOOK_FILTER attribute not available")

    try:
        search = search.include_on_results(DataProduct.DATA_PRODUCT_STATUS)
    except AttributeError:
        pass

    try:
        search = search.include_on_results(DataProduct.DATA_PRODUCT_CRITICALITY)
    except AttributeError:
        pass

    try:
        search = search.include_on_results(DataProduct.DATA_PRODUCT_SENSITIVITY)
    except AttributeError:
        pass

    try:
        search = search.include_on_results(DataProduct.DATA_PRODUCT_VISIBILITY)
    except AttributeError:
        pass

    data_products = []

    try:
        response = client.asset.search(search.to_request())

        for asset in response:
            if isinstance(asset, DataProduct):
                data_products.append(asset)
                logger.info(f"Found data product: {asset.name}")
    except Exception as e:
        logger.error(f"Error searching for data products: {e}")
        raise

    logger.info(f"Found {len(data_products)} data products")
    return data_products


def get_data_product_assets(client: AtlanClient, data_product: DataProduct) -> list[Asset]:
    """
    Retrieve all assets associated with a data product.
    Uses the DataProduct.get_assets() method which utilizes the dataProductAssetsDSL.
    """
    logger.info(f"Retrieving assets for data product: {data_product.name}")

    assets = []

    try:
        # First, we need to get the full data product with the DSL
        # The search result might not have all attributes, so we fetch by GUID
        full_dp = client.asset.get_by_guid(
            guid=data_product.guid,
            asset_type=DataProduct,
            ignore_relationships=False
        )

        if not full_dp:
            logger.warning(f"Could not retrieve full data product for {data_product.name}")
            return assets

        # Check if DSL is available
        dsl = getattr(full_dp, 'data_product_assets_d_s_l', None)
        if not dsl:
            logger.warning(f"No asset DSL defined for data product: {data_product.name}")
            return assets

        # Use the get_assets method to retrieve associated assets
        # Try different method signatures as pyatlan API may vary by version
        attributes_list = [
            "name",
            "qualifiedName",
            "description",
            "userDescription",
            "ownerUsers",
            "ownerGroups",
            "certificateStatus",
            "certificateStatusMessage",
            "atlanTags",
            "assignedTerms",
            "connectorName",
            "connectionQualifiedName",
            "createdBy",
            "updatedBy",
            "createTime",
            "updateTime",
        ]

        try:
            # Try as static method with positional args: get_assets(client, data_product, attributes)
            product_assets = DataProduct.get_assets(client, full_dp, attributes_list)

            for asset in product_assets:
                assets.append(asset)
                logger.debug(f"  Found asset: {asset.name} ({asset.type_name})")

        except TypeError as te:
            logger.warning(f"First get_assets attempt failed: {te}")
            try:
                # Try alternate signature: get_assets(data_product, client, attributes)
                product_assets = DataProduct.get_assets(full_dp, client, attributes_list)

                for asset in product_assets:
                    assets.append(asset)
                    logger.debug(f"  Found asset: {asset.name} ({asset.type_name})")

            except TypeError as te2:
                logger.warning(f"Second get_assets attempt failed: {te2}")
                try:
                    # Try as instance method on data product
                    product_assets = full_dp.get_assets(client, attributes_list)

                    for asset in product_assets:
                        assets.append(asset)
                        logger.debug(f"  Found asset: {asset.name} ({asset.type_name})")

                except Exception as e3:
                    logger.warning(f"Instance method get_assets failed: {e3}")
                    # Fallback: Try to parse and execute the DSL manually
                    assets = get_assets_from_dsl(client, dsl)

        except Exception as e:
            logger.warning(f"Error using get_assets method: {e}")
            # Fallback: Try to parse and execute the DSL manually
            assets = get_assets_from_dsl(client, dsl)

    except Exception as e:
        logger.error(f"Error retrieving assets for data product {data_product.name}: {e}")

    logger.info(f"  Retrieved {len(assets)} assets for {data_product.name}")
    return assets


def get_assets_from_dsl(client: AtlanClient, dsl: str) -> list[Asset]:
    """
    Fallback method to retrieve assets by executing the DSL directly.
    """
    assets = []

    try:
        dsl_dict = json.loads(dsl)

        from pyatlan.model.search import IndexSearchRequest, DSL

        # Build search request from the DSL
        search_request = IndexSearchRequest(
            dsl=DSL(
                query=dsl_dict.get("query"),
                post_filter=dsl_dict.get("post_filter")
            ),
            attributes=[
                "name",
                "qualifiedName",
                "description",
                "userDescription",
                "ownerUsers",
                "ownerGroups",
                "certificateStatus",
                "certificateStatusMessage",
                "connectorName",
                "connectionQualifiedName",
                "createdBy",
                "updatedBy",
                "createTime",
                "updateTime",
            ],
            relation_attributes=["atlanTags", "assignedTerms"]
        )

        response = client.asset.search(search_request)

        for asset in response:
            assets.append(asset)

    except json.JSONDecodeError as e:
        logger.error(f"Failed to parse DSL JSON: {e}")
    except Exception as e:
        logger.error(f"Error executing DSL search: {e}")

    return assets


def write_csv_output(
    data_products_with_assets: list[tuple[DataProduct, list[Asset]]],
    client: AtlanClient,
    output_file: str
):
    """
    Write the data products and their assets to a CSV file.
    Format: data product row, followed by its asset rows, then next data product, etc.
    """
    logger.info(f"Writing output to {output_file}")

    # Define CSV headers
    common_headers = [
        "row_type",  # "DATA_PRODUCT" or "ASSET"
        "parent_data_product",  # For assets, the name of the parent data product
        "guid",
        "qualified_name",
        "name",
        "display_name",
        "type_name",
        "description",
        "certificate_status",
        "certificate_status_message",
        "atlan_tags",
        "assigned_terms",
        "owners",
        "custom_metadata",
        "created_by",
        "updated_by",
        "create_time",
        "update_time",
        "connector_name",
        "connection_qualified_name",
    ]

    # Data product specific headers
    dp_specific_headers = [
        "data_domain_name",
        "data_product_status",
        "data_product_criticality",
        "data_product_sensitivity",
        "data_product_visibility",
        "data_product_score",
        "data_product_assets_dsl",
        "data_product_assets_playbook_filter",
    ]

    all_headers = common_headers + dp_specific_headers

    with open(output_file, 'w', newline='', encoding='utf-8') as csvfile:
        writer = csv.DictWriter(csvfile, fieldnames=all_headers, extrasaction='ignore')
        writer.writeheader()

        for data_product, assets in data_products_with_assets:
            # Write data product row
            dp_metadata = format_data_product_metadata(data_product, client)
            dp_row = {
                "row_type": "DATA_PRODUCT",
                "parent_data_product": "",
                **dp_metadata
            }
            writer.writerow(dp_row)

            # Write asset rows for this data product
            for asset in assets:
                asset_metadata = format_asset_metadata(asset, client)
                asset_row = {
                    "row_type": "ASSET",
                    "parent_data_product": data_product.name,
                    **asset_metadata
                }
                writer.writerow(asset_row)

    logger.info(f"Successfully wrote {output_file}")


def main():
    """
    Main function to orchestrate the data product extraction process.
    """
    logger.info("=" * 60)
    logger.info("Atlan Data Products Extraction Script")
    logger.info("=" * 60)

    # Validate configuration
    if ATLAN_BASE_URL == "https://your-tenant.atlan.com" or ATLAN_API_TOKEN == "your-api-token-here":
        logger.error("Please update ATLAN_BASE_URL and ATLAN_API_TOKEN in the script before running.")
        return

    try:
        # Initialize client
        client = get_atlan_client()

        # Get all data products
        data_products = get_all_data_products(client)

        if not data_products:
            logger.warning("No data products found in the tenant.")
            return

        # Collect data products with their assets
        data_products_with_assets = []

        for dp in data_products:
            assets = get_data_product_assets(client, dp)
            data_products_with_assets.append((dp, assets))

        # Write output to CSV
        write_csv_output(data_products_with_assets, client, OUTPUT_CSV_FILE)

        # Print summary
        total_assets = sum(len(assets) for _, assets in data_products_with_assets)
        logger.info("=" * 60)
        logger.info("Extraction Complete!")
        logger.info(f"  Data Products: {len(data_products)}")
        logger.info(f"  Total Assets: {total_assets}")
        logger.info(f"  Output File: {OUTPUT_CSV_FILE}")
        logger.info("=" * 60)

    except Exception as e:
        logger.error(f"Error during extraction: {e}")
        raise


if __name__ == "__main__":
    main()
