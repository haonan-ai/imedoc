{
  description = "imedoc — Zero-dependency Linux CJK IME doctor, smart setup, Fcitx5 themes, Sogou .scel dict importer, and local Web UI";

  inputs = {
    nixpkgs.url = "github:NixOS/nixpkgs/nixos-unstable";
  };

  outputs = { self, nixpkgs }:
    let
      systems = [ "x86_64-linux" "aarch64-linux" ];
      forAllSystems = f: nixpkgs.lib.genAttrs systems (system: f nixpkgs.legacyPackages.${system});
    in
    {
      packages = forAllSystems (pkgs:
        let
          imedoc = pkgs.python3Packages.buildPythonApplication {
            pname = "imedoc";
            version = "0.32.0";;
            pyproject = true;
            src = ./.;

            build-system = [ pkgs.python3Packages.setuptools ];

            postInstall = ''
              install -Dm644 assets/imedoc.svg $out/share/icons/hicolor/scalable/apps/imedoc.svg
              mkdir -p $out/share/applications
              PYTHONPATH=src ${pkgs.python3}/bin/python3 -c \
                "from imedoc.desktop_entry import render_desktop_entry; print(render_desktop_entry('imedoc ui', icon_ref='imedoc'), end='')" \
                > $out/share/applications/imedoc.desktop
            '';

            meta = with pkgs.lib; {
              description = "Zero-dependency Linux CJK IME doctor, smart setup, app fixer, theme & Sogou .scel dict importer";
              homepage = "https://github.com/haonan-ai/imedoc";
              license = licenses.mit;
              platforms = platforms.linux;
              mainProgram = "imedoc";
            };
          };
        in
        {
          inherit imedoc;
          default = imedoc;
        }
      );

      apps = forAllSystems (pkgs: {
        default = {
          type = "app";
          program = "${self.packages.${pkgs.system}.default}/bin/imedoc";
        };
      });
    };
}
