# Tools that build the score bank. nixpkgs is pinned to the same commit as Pipoforte's own shell.
{
  description = "pipoforte-xml: free piano scores and their signatures for Pipoforte";
  inputs.nixpkgs.url = "github:NixOS/nixpkgs/c555305170f8bdcc9d420912c04cdf3d6d61d08c";
  outputs = { self, nixpkgs }:
    let pkgs = nixpkgs.legacyPackages.x86_64-linux; in {
      devShells.x86_64-linux.default = pkgs.mkShell {
        packages = [
          (pkgs.python3.withPackages (ps: with ps; [
            lxml numpy numba pytest
            # eval only: homr's detection on test pages
            opencv4 pillow onnxruntime onnx requests typing-extensions pypdfium2 editdistance
          ]))
        ];
      };
    };
}
