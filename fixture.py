import copy
import json
import sys
from pathlib import Path
import xml.etree.ElementTree as ET
from zipfile import ZipFile, ZIP_DEFLATED

C = "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"
P = "http://schemas.microsoft.com/3dmanufacturing/production/2015/06"
ET.register_namespace("", C)
ET.register_namespace("p", P)
with ZipFile(sys.argv[1]) as z:
    files = {n: z.read(n) for n in z.namelist()}
project = json.loads(files["Metadata/project_settings.config"])
project.update({"enable_support": "1", "reduce_infill_retraction": "1", "support_type": "normal(auto)"})
if project.get("use_relative_e_distances") == "1":
    project["before_layer_change_gcode"] = "G92 E0\n" + project.get("before_layer_change_gcode", "")
files["Metadata/project_settings.config"] = json.dumps(project).encode()
main = ET.fromstring(files["3D/3dmodel.model"])
build = main.find(f"{{{C}}}build")
item = copy.deepcopy(build[0])
item.set(f"{{{P}}}UUID", "00000004-b1ec-4553-aec9-835e5b724bb4")
transform = item.get("transform").split()
width = max(float(x.split("x")[0]) for x in project["printable_area"]) - min(float(x.split("x")[0]) for x in project["printable_area"])
transform[-3] = str(float(transform[-3]) + width * 1.2)
item.set("transform", " ".join(transform))
build.append(item)
files["3D/3dmodel.model"] = ET.tostring(main, encoding="utf-8", xml_declaration=True)
settings = ET.fromstring(files["Metadata/model_settings.config"])
plate = settings.find("plate")
second = copy.deepcopy(plate)
for metadata in second.iter("metadata"):
    key = metadata.get("key")
    if key in {"plater_id", "instance_id", "identify_id"}:
        metadata.set("value", {"plater_id":"2", "instance_id":"1", "identify_id":"23"}[key])
    if key.endswith("_file"):
        metadata.set("value", "")
settings.insert(list(settings).index(plate)+1, second)
files["Metadata/model_settings.config"] = ET.tostring(settings, encoding="utf-8", xml_declaration=True)

# Use a closed shelf with an overhang on both sides. Coordinates compensate
# for the source component transform of +20, +20, +2 mm.
cells = {(x,y,z) for x in range(8) for y in range(6) for z in range(5)
         if z == 4 or 3 <= x <= 4}
faces = [((-1,0,0),[(0,0,0),(0,0,1),(0,1,1),(0,1,0)]),
         ((1,0,0),[(1,0,0),(1,1,0),(1,1,1),(1,0,1)]),
         ((0,-1,0),[(0,0,0),(1,0,0),(1,0,1),(0,0,1)]),
         ((0,1,0),[(0,1,0),(0,1,1),(1,1,1),(1,1,0)]),
         ((0,0,-1),[(0,0,0),(0,1,0),(1,1,0),(1,0,0)]),
         ((0,0,1),[(0,0,1),(1,0,1),(1,1,1),(0,1,1)])]
path = "3D/Objects/coupon.stl_1.model"
model = ET.fromstring(files[path])
mesh = model.find(f".//{{{C}}}mesh")
mesh.clear()
vertices, triangles = [ET.SubElement(mesh, f"{{{C}}}{tag}") for tag in ("vertices","triangles")]
ids = {}
for x,y,z in sorted(cells):
    for (dx,dy,dz), corners in faces:
        if (x+dx,y+dy,z+dz) in cells:
            continue
        quad = []
        for a,b,c in corners:
            pos = (4*(x+a)-36,4*(y+b)-32,3*(z+c)-2)
            if pos not in ids:
                ids[pos] = len(ids)
                ET.SubElement(vertices, f"{{{C}}}vertex", dict(zip("xyz", map(str,pos))))
            quad.append(ids[pos])
        for a,b,c in ((0,1,2),(0,2,3)):
            ET.SubElement(triangles, f"{{{C}}}triangle", {"v1":str(quad[a]),"v2":str(quad[b]),"v3":str(quad[c])})
files[path] = ET.tostring(model, encoding="utf-8", xml_declaration=True)
with ZipFile(sys.argv[2], "w", ZIP_DEFLATED) as result:
    for name,data in files.items():
        if not name.endswith(("slice_info.config","filament_sequence.json")):
            result.writestr(name,data)
print(f"Project has {len(build)} plates/instances, {len(triangles)} triangles and overhangs")
