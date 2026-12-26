function toggleSources(elementId) {
    var row = document.getElementById(elementId);
    if (row) {
        if (row.classList.contains('expanded')) {
            row.classList.remove('expanded');
        } else {
            row.classList.add('expanded');
        }
    }
}
