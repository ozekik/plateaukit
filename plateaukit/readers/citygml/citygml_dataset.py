import posixpath
import re
import zipfile
from os import PathLike
from pathlib import Path, PurePosixPath

from .source import archive_codelists, filesystem, local_codelists
from bidict import bidict
from lxml import etree

from plateaukit.config import Config
from plateaukit.readers.citygml import constants
from plateaukit.readers.citygml.parsers import CodelistParser


class CityGMLDataset:
    """A (PLATEAU) CityGML dataset.

    Attributes:
        dataset_id: Dataset ID.
    """

    dataset_id: str

    def __init__(self, dataset_id: str | PathLike):
        """Initialize a dataset.

        Args:
            dataset_id: Dataset ID
        """
        # TODO: Support zip file as input

        self.dataset_id = str(dataset_id)

        config = Config()
        record = config.datasets.get(self.dataset_id, None)

        if not record:
            raise RuntimeError("Missing dataset record")

        if "citygml" not in record:
            raise RuntimeError("Missing CityGML data")

        file_path = Path(record["citygml"])

        self.file_path = file_path

    def udx_dirs(self):
        """List UDX directories in the dataset."""

        pat = re.compile(r".*udx\/([^\/]*?)\/$")

        if self.file_path.is_dir():
            return {
                d.name: str(d) for d in (self.file_path / "udx").iterdir() if d.is_dir()
            }
        with zipfile.ZipFile(self.file_path) as f:
            namelist = f.namelist()
            dirs = {
                pat.match(target).group(1): str(Path("/", pat.match(target).group(0)))
                for target in namelist
                if pat.match(target)
            }

        return dirs

    def _list_udx_files(self, udx_type: str):
        """List files of a udx type in the dataset."""

        udx_dirs = self.udx_dirs()

        if udx_type not in udx_dirs:
            raise RuntimeError(f"Missing udx directory: {udx_type}")

        if self.file_path.is_dir():
            return sorted(str(p) for p in Path(udx_dirs[udx_type]).glob("*.gml"))
        pat = re.compile(rf".*udx\/{udx_type}\/[^\/]*\.gml$")
        with zipfile.ZipFile(self.file_path) as f:
            namelist = f.namelist()
            files = list(filter(lambda x: pat.match(x), namelist))
            # NOTE: zipfs requires POSIX path
            files = [str(PurePosixPath("/", target)) for target in files]

        return files

    def scan_attributes(self, udx_type: str):
        """Scan city object properties in the dataset."""

        files = self._list_udx_files(udx_type)

        codelists = self.codelists()

        archive = None if self.file_path.is_dir() else self.file_path
        zip_fs = filesystem(archive)

        try:
            props = []

            for file in files:
                # TODO: Possibly should be PurePosixPath when in zip
                base_path = Path(file).parent

                with zip_fs.open(file, "rb") as f:
                    # Get namespace map
                    itertree = etree.iterparse(f, events=("end",))
                    _, root = next(itertree)
                    f.seek(0)
                    infile_nsmap = bidict(root.nsmap)

                    tag = f"{{{infile_nsmap['core']}}}cityObjectMember"
                    itertree = etree.iterparse(f, events=("end",), tag=tag)
                    for _ev, co_root in itertree:
                        it = co_root.iterchildren()
                        city_obj = next(it)

                        for el in city_obj:
                            _qname = etree.QName(el)
                            ns = _qname.namespace
                            localname = _qname.localname
                            ns_prefix = infile_nsmap.inverse.get(ns, None)
                            if ns_prefix:
                                qname = f"{ns_prefix}:{localname}"
                            else:
                                qname = _qname.text

                            prop = {
                                "tag": qname,
                            }

                            if (
                                "gen" in infile_nsmap
                                and el.tag
                                == f"{{{infile_nsmap['gen']}}}stringAttribute"
                            ):
                                name = el.attrib["name"]
                                prop["name"] = name

                            elif (
                                "uro" in infile_nsmap
                                and el.tag
                                == f"{{{infile_nsmap['uro']}}}keyValuePairAttribute"
                            ):
                                for child in el.iterfind(
                                    "./uro:KeyValuePairAttribute", infile_nsmap
                                ):
                                    # print("child", child)
                                    el_key = child.find("./uro:key", infile_nsmap)
                                    key = el_key.text
                                    codelist_path = el_key.attrib.get("codeSpace", None)
                                    if codelist_path:
                                        path = posixpath.normpath(
                                            posixpath.join(
                                                base_path.as_posix(), codelist_path
                                            )
                                        )
                                        label = codelists.get(path, {}).get(key)
                                        if label:
                                            prop["name"] = label

                            if "name" not in prop:
                                if qname in constants.tag_display_names:
                                    prop["name"] = constants.tag_display_names[
                                        qname
                                    ].get("ja", None)
                                else:
                                    prop["name"] = localname

                            if prop not in props:
                                props.append(prop)
                                yield prop
                                # logger.debug(f"{prop}")

                        # co_root.clear()  # NOTE: Bad performance impact
                        co_root.clear()  # NOTE: Unnecessary?
        finally:
            if archive:
                zip_fs.close()

    def codelists(self):
        """Load all dataset dictionaries keyed by normalized paths."""
        archive = None if self.file_path.is_dir() else self.file_path
        if archive:
            with zipfile.ZipFile(archive) as z:
                names = archive_codelists(z.namelist())
        else:
            names = local_codelists(self.file_path)
        fs = filesystem(archive)
        result = {}
        try:
            for name in names:
                with fs.open(name, "rb") as stream:
                    result[Path(name).as_posix() if not archive else name] = (
                        CodelistParser().parse(stream)
                    )
        finally:
            if archive:
                fs.close()
        return result
