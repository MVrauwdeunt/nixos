{ inputs, pkgs }:

inputs.sextant.packages.${pkgs.stdenv.hostPlatform.system}.sextant.overrideAttrs
  (old: {
    pname = "sextant-gate-runner";

    subPackages = [ "cmd/gate-runner" ];

    patches = (old.patches or []) ++ [
      ./patches/sextant-pull-gate.patch
    ];

    postInstall = "";

    doCheck = true;

    nativeCheckInputs = (old.nativeCheckInputs or []) ++ [
      pkgs.git
    ];

    postCheck = (old.postCheck or "") + ''
      go test ./internal/platform/pullgate
    '';

    meta = old.meta // {
      mainProgram = "gate-runner";
    };
  })
