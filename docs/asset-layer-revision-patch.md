# Asset Layer Revision Patch

资产修订使用 `AssetRevisionPatch` 表达。每次修订绑定 `parent_hash`、父 revision、`changed_paths`、`preserve_paths`、子 snapshot hash 和 patch hash。

`create()` 会拒绝未声明字段漂移，也会拒绝 preserve path 被修改。`apply_patch()` 先验证 parent hash，再重放 patch，最后验证 child hash。

图片修订应只声明图片引用和视觉锚点路径。语气、表演、空间、对白和声音字段应列入 `preserve_paths`。表演修订可以声明表演字段，但必须保留未修改的引用、空间和声音字段。

Changed and preserved paths cannot overlap by equality or ancestor/descendant relationship. A patch that changes `performance` while preserving `performance.emotion` is rejected.

The patch hash and child snapshot hash are part of the downstream constraint package identity. Production review must reject a receipt whose package identity does not match the applied patch child hash.
