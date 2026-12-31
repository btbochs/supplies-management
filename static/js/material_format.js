/**
 * 物资信息的统一显示格式。
 * @param {object} material - 包含 code, name, spec, texture, pressure, standard 属性的对象
 * @returns {string}
 */
function formatMaterialDisplay(material) {
    var parts = [];
    if (material.code) parts.push(material.code);
    if (material.name) parts.push(material.name);
    if (material.spec) parts.push(material.spec);
    if (material.texture) parts.push(material.texture);
    if (material.pressure) parts.push(material.pressure);
    if (material.standard) parts.push(material.standard);
    return parts.join(' ');
}

if (typeof module !== 'undefined' && module.exports) {
    module.exports = { formatMaterialDisplay: formatMaterialDisplay };
}
