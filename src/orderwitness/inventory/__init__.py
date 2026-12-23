"""What is installed in each guest image, and what OSV knows about it.

The script in ``guest/`` runs inside an image under the replay boundary and lists its
Python distributions and Debian packages. The controller checks that reading, writes it
as a CycloneDX inventory beside the recipe, and can ask OSV about the inventories' packages.
"""
