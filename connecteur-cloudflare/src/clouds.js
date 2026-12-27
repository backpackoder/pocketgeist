// Second Worker (wrangler.clouds.toml) : il ne sert que /c/…, les pages des clouds et des écrans partagés, à une AUTRE adresse
// que la page de connexion. Une page vient de chez quelqu'un : à la même adresse, son code pourrait agir sur la connexion d'un
// autre. Même programme et mêmes objets que le connecteur ; SEULEMENT_CLOUDS ferme tout le reste.
import connecteur from "./index.js";
export default connecteur;
