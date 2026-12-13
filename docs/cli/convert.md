# PLATEAU都市モデルの変換 (CLI)

## GeoJSON形式でエクスポート

`plateaukit export-geojson` コマンドを使用して、PLATEAU の CityGML ファイルを <a href="https://gis-oer.github.io/gitbook/book/materials/web_gis/GeoJSON/GeoJSON.html" target="_blank">GeoJSON</a> ファイルに変換することができます。

`--ground` オプションを指定すると、地物ごとに最も低い点の標高が 0 になるように高さを調整します。

!!! note ""
    生成したGeoJSONファイルは [geojson.io](https://geojson.io/) や[地理院地図 (電子国土Web)](https://maps.gsi.go.jp/) などにドラッグ&ドロップしてプレビューできます。

```bash title="例: 建造物 (bldg) データからLOD0/1相当のGeoJSONを生成"
plateaukit export-geojson --dataset plateau-13101-chiyoda-ku-2023 -t bldg /tmp/chiyoda-ku_bldg.json
```

<div class="result" markdown>

```json
{
  "type": "FeatureCollection",
  "features": [
    {
      "type": "Feature",
      "geometry": {
        "type": "Polygon",
        "coordinates": [
          [
            [139.759939, 35.658638, 11.195],
            [139.759957, 35.658628, 11.195],
            [139.75997, 35.658642, 11.195],
            [139.759971, 35.658643, 11.195],
            [139.759999, 35.658676, 11.195],
            [139.759997, 35.658677, 11.195],
            [139.759986, 35.658683, 11.195],
            [139.760003, 35.658703, 11.195],
            [139.759813, 35.658813, 11.195],
            [139.759783, 35.658778, 11.195],
            [139.759826, 35.658718, 11.195],
            [139.759857, 35.6587, 11.195],
            [139.759848, 35.65869, 11.195],
            [139.759866, 35.65868, 11.195],
            [139.759939, 35.658638, 11.195]
          ]
        ]
      },
      "properties": {
        "id": "BLD_1afa2b8d-ad6c-41f8-85a8-2c482717e5a5",
        "measuredHeight": 11.0
      }
    },
    // ...
  ]
}
```

</div>

## CityJSON形式でエクスポート

`plateaukit export-cityjson` コマンドを使用して、PLATEAU の CityGML ファイルを <a href="https://www.cityjson.org/" target="_blank">CityJSON</a> ファイルに変換することができます。(現在 LOD1, LOD2 をサポート)

`--ground` オプションを指定すると、地物ごとに最も低い点の標高が 0 になるように高さを調整します。

!!! note ""
    生成したCityJSONファイルは [CityJSON Ninja](https://ninja.cityjson.org/) などでプレビューできます。

```bash title="例: 建造物 (bldg) データからLOD1とLOD2相当のCityJSONを生成"
plateaukit export-cityjson --dataset plateau-13101-chiyoda-ku-2023 /tmp/chiyoda-ku_bldg.city.json -t bldg
```

<div class="result" markdown>

```json
{
  "type": "CityJSON",
  "version": "2.0",
  "extensions": {},
  "transform": { "scale": [1.0, 1.0, 1.0], "translate": [0.0, 0.0, 0.0] },
  "metadata": {
    "referenceSystem": "https://www.opengis.net/def/crs/EPSG/0/3857"
  },
  "CityObjects": {
    "BLD_fc50c7d9-76ac-4576-bfbd-f37c74410928": {
      "type": "Building",
      "geometry": [
        {
          "type": "Solid",
          "lod": "1",
          "boundaries": [
            [
              [[0, 1, 2, 3, 4, 5, 6, 7]],
              [[0, 7, 8, 9]],
              [[7, 6, 10, 8]],
              [[6, 5, 11, 10]],
              [[5, 4, 12, 11]],
              [[4, 3, 13, 12]],
              [[3, 2, 14, 13]],
              [[2, 1, 15, 14]],
              [[1, 0, 9, 15]],
              [[9, 8, 10, 11, 12, 13, 14, 15]]
            ]
          ]
        }
      ]
    },
    // ...
  }
}
```

</div>

データセットの代わりに、ファイルを直接指定して変換することも可能です。

```bash title="例: ファイルを指定"
plateaukit export-cityjson ./udx/bldg/53395548_bldg_6697_2_op.gml /tmp/53395548_bldg_6697_2_op.city.json
```
