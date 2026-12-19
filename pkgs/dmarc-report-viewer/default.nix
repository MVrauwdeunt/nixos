{
  lib,
  stdenvNoCC,
  fetchurl,
  unzip,
}:

stdenvNoCC.mkDerivation rec {
  pname = "dmarc-report-viewer";
  version = "2.7.2";

  src = fetchurl {
    url = "https://github.com/cry-inc/dmarc-report-viewer/releases/download/${version}/linux-x86_64.zip";
    sha256 = "ec777396ed3138cb67f24048914c3b469bacf08b3f4d9194415296f527ea94ed";
  };

  nativeBuildInputs = [ unzip ];

  dontUnpack = true;
  dontConfigure = true;
  dontBuild = true;
  dontStrip = true;
  dontPatchELF = true;

  installPhase = ''
    runHook preInstall

    unzip -q "$src" -d unpacked

    binary=$(find unpacked -type f -name dmarc-report-viewer -print -quit)
    test -n "$binary"

    install -Dm755 "$binary" "$out/bin/dmarc-report-viewer"

    runHook postInstall
  '';

  meta = {
    description = "Lightweight DMARC and SMTP TLS report viewer";
    homepage = "https://github.com/cry-inc/dmarc-report-viewer";
    license = lib.licenses.mit;
    platforms = [ "x86_64-linux" ];
    mainProgram = "dmarc-report-viewer";
  };
}
